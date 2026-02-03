import { Node } from '@tiptap/core'
import type { NodeViewRenderer, NodeViewRendererProps } from '@tiptap/core'
import { Plugin, PluginKey, TextSelection } from 'prosemirror-state'
import { keymap } from 'prosemirror-keymap'
import { Extension, type Command } from '@tiptap/core'
import debounce from 'lodash-es/throttle'
import { customMarkdownSerializer } from './CustomMarkdownSerializer'
import { DocumentService } from '~/services/documentService'
import { useBlockSyncQueueStore, BlockOperation } from '~/store/blockSyncQueue'
import { useContentStore } from '~/store/content'
import { useBlockMapperStore } from '~/store/blockMapper'
import type { EditorView } from 'prosemirror-view'
import type { Node as ProseNode } from 'prosemirror-model'

const contentStore = useContentStore()
const blockMapper = useBlockMapperStore()
const syncQueue = useBlockSyncQueueStore()

// Helper function to check if block_id is a real ID (not temporary)
function isRealBlockId(blockId: string | number | null): boolean {
  if (!blockId) return false

  const idStr = String(blockId)
  // Check if it's a simple number (like "12") and not a temporary ID (like "temp-12")
  return /^\d+$/.test(idStr) && !idStr.startsWith('temp-')
}

function resolveBlockId(blockId: string | number | null): number | null {
  return blockMapper.resolveId(blockId)
}

// Helper function to create text node safely (empty strings not allowed in ProseMirror)
function createSafeText(schema: any, text: string | null | undefined): any {
  const safeText = (text || '').trim() || '\u200B' // Use zero-width space if empty
  return schema.text(safeText)
}

// Maps TipTap node names to backend section types
function getTagName(tag?: string): string {
  if (!tag) return 'Paragraph'
  switch (tag) {
    case 'heading':
    case 'Heading':
      return 'Heading'
    case 'paragraph':
    case 'Paragraph':
      return 'Paragraph'
    case 'bulletList':
    case 'orderedList':
    case 'list':
    case 'List':
    case 'listItem':
      return 'List'
    case 'blockquote':
    case 'Quote':
      return 'Quote'
    case 'codeBlock':
    case 'Code':
      return 'Code'
    case 'table':
    case 'Table':
      return 'Table'
    default:
      return 'Paragraph'
  }
}

// ------------------------------------------------
// Custom Node Definition
// ------------------------------------------------
export const CustomBlock = Node.create({
  name: 'customBlock',
  content: 'block+',
  group: 'block',

  addAttributes() {
    return {
      id: { default: null },
      position: { default: null },
      type: { default: null },
      level: { default: null },
      target_id: { default: null }
    }
  },

  parseHTML() {
    return [
      {
        tag: 'div[data-block-id]',
        getAttrs: (element) => {
          const el = element as HTMLElement
          const attrs = {
            id: el.getAttribute('data-block-id'),
            position: el.getAttribute('data-position'),
            type: el.getAttribute('data-type'),
            level: el.getAttribute('data-level'),
            target_id: el.getAttribute('data-target-id')
          }
          return attrs
        }
      }
    ]
  },

  renderHTML({ HTMLAttributes }) {
    return [
      'div',
      {
        ...HTMLAttributes,
        'data-block-id': HTMLAttributes.id,
        'data-position': HTMLAttributes.position,
        'data-type': HTMLAttributes.type,
        'data-level': HTMLAttributes.level,
        'data-target-id': HTMLAttributes.target_id,
        class: 'customBlock relative pl-12'
      },
      0
    ]
  },

  addNodeView() {
    return (({ node }: NodeViewRendererProps) => {
      const sendToQueue = debounce(
        (markdown: string, firstChildTag?: string) => {
          const block_id = node.attrs.id
          const type = getTagName(firstChildTag ?? node.attrs.type)

          syncQueue.enqueue({
            id: `update-${block_id}-${Date.now()}`,
            operation: BlockOperation.UPDATE,
            blockId: block_id,
            data: {
              level: Number(node.attrs.level) ?? undefined,
              type,
              target_id: Number(node.attrs.target_id) ?? undefined,
              markdown
            }
          })
        },
        800,
        { leading: false, trailing: true }
      )

      return {
        update: (updatedNode: ProseNode) => {
          if (updatedNode.type.name === this.name) {
            const markdown = customMarkdownSerializer.serialize(updatedNode)
            const firstChildTag = updatedNode.content?.content?.[0]?.type.name
            sendToQueue(markdown, firstChildTag)
          }
          return true
        }
      } as any
    }) as unknown as NodeViewRenderer
  }
})

// ------------------------------------------------
// Helper: Create block on server
// ------------------------------------------------
async function createBlockOnServer(
  tempId: string,
  view: EditorView,
  pos: number
) {
  try {
    const { state } = view
    const $pos = state.doc.resolve(pos)

    let prevPosition: string | null = null
    let nextPosition: string | null = null

    // Prefer using mapper's maintained order for positions
    const index = $pos.index()
    const neighbors = blockMapper.getPrevNextPositionsForIndex(index)
    prevPosition = neighbors.prevPosition
    nextPosition = neighbors.nextPosition

    // Get adjacent IDs for retry logic (needed when blocks haven't been created yet)
    // Note: When inserting at index, prev is at index-1, next is at index (before insertion)
    const prevId =
      index > 0 && blockMapper.orderedIds.length > index - 1
        ? blockMapper.orderedIds[index - 1]
        : null
    const nextId =
      blockMapper.orderedIds.length > index
        ? blockMapper.orderedIds[index]
        : null

    syncQueue.enqueue({
      id: `create-${tempId}`,
      operation: BlockOperation.CREATE,
      blockId: tempId,
      data: {
        prevPosition,
        nextPosition,
        prevId,
        nextId,
        type: 'Paragraph',
        content: ''
      }
    })
  } catch (error) {
    console.error('❌ Error creating block:', error)
  }
}

// ------------------------------------------------
// PreventRootBlockDelete Extension
// ------------------------------------------------
export const PreventRootBlockDelete = Extension.create({
  name: 'preventRootBlockDelete',

  addCommands(): Partial<any> {
    return {
      deleteCustomBlock:
        (): Command =>
          ({ state, dispatch }) => {
            const { selection, tr } = state
            const { $from } = selection

            for (let d = $from.depth; d > 0; d--) {
              const node = $from.node(d)
              if (node.type.name === 'customBlock') {
                const pos = $from.before(d)
                if (dispatch) {
                  tr.delete(pos, pos + node.nodeSize)
                  dispatch(tr)
                }
                return true
              }
            }
            return false
          }
    }
  },

  addProseMirrorPlugins() {
    return [
      new Plugin({
        key: new PluginKey('trackDeletedCustomBlocks'),
        props: {
          handlePaste(view, event, slice) {
            const { state, dispatch } = view
            const { selection } = state
            const { $from, $to } = selection

            // Check if there's a selection (text selected)
            const hasSelection = selection.from !== selection.to

            // Get pasted HTML and plain text from clipboard
            const html = event.clipboardData?.getData('text/html') || ''
            const text = event.clipboardData?.getData('text/plain') || ''

            // Parse HTML to detect block types
            const parseBlockType = (
              htmlContent: string,
              textContent: string
            ): { type: string; level?: number | null; listType?: string } => {
              // If we have HTML, try to parse it
              if (htmlContent) {
                // Create a temporary DOM element to parse HTML
                const tempDiv = document.createElement('div')
                tempDiv.innerHTML = htmlContent

                // Check for headings
                const h1 = tempDiv.querySelector('h1')
                if (h1) return { type: 'Heading', level: 1 }

                const h2 = tempDiv.querySelector('h2')
                if (h2) return { type: 'Heading', level: 2 }

                const h3 = tempDiv.querySelector('h3')
                if (h3) return { type: 'Heading', level: 3 }

                const h4 = tempDiv.querySelector('h4')
                if (h4) return { type: 'Heading', level: 4 }

                const h5 = tempDiv.querySelector('h5')
                if (h5) return { type: 'Heading', level: 5 }

                const h6 = tempDiv.querySelector('h6')
                if (h6) return { type: 'Heading', level: 6 }

                // Check for list items (could be bullet or ordered list)
                const li = tempDiv.querySelector('li')
                if (li) {
                  // First check for data-list-type attribute (set during extraction)
                  const listTypeAttr = li.getAttribute('data-list-type')
                  if (listTypeAttr === 'ul' || listTypeAttr === 'ol') {
                    return { type: 'List', listType: listTypeAttr }
                  }
                  // Check if the li is inside a ul or ol
                  let parent = li.parentElement
                  while (parent && parent !== tempDiv) {
                    const parentTag = parent.tagName.toLowerCase()
                    if (parentTag === 'ul' || parentTag === 'ol') {
                      return { type: 'List', listType: parentTag }
                    }
                    parent = parent.parentElement
                  }
                  // Also check if there's a ul/ol in the structure
                  const ul = tempDiv.querySelector('ul')
                  const ol = tempDiv.querySelector('ol')
                  if (ul) return { type: 'List', listType: 'ul' }
                  if (ol) return { type: 'List', listType: 'ol' }
                }

                // Check for blockquote
                const blockquote = tempDiv.querySelector('blockquote')
                if (blockquote) return { type: 'Quote' }

                // Check for code blocks
                const pre = tempDiv.querySelector('pre')
                const code = tempDiv.querySelector('code')
                if (pre || code) return { type: 'Code' }

                // Check for tables
                const table = tempDiv.querySelector('table')
                if (table) return { type: 'Table' }
              }

              // Check for markdown-style headings in plain text
              if (textContent.trim().startsWith('#')) {
                const match = textContent.trim().match(/^(#{1,6})\s+(.+)$/)
                if (match) {
                  const level = match[1].length
                  return { type: 'Heading', level }
                }
              }

              // Default to Paragraph
              return { type: 'Paragraph', level: null, listType: undefined }
            }

            // Split HTML by block elements or by lines if no HTML structure
            let blockElements: Array<{
              html: string
              text: string
              type: string
              level?: number | null
              listType?: string
              listItems?: Array<{ html: string; text: string }>
            }> = []

            if (html) {
              // Parse HTML structure to extract blocks
              const tempDiv = document.createElement('div')
              tempDiv.innerHTML = html

              // Extract blocks, grouping consecutive list items from the same list
              // Also preserve table structures as single blocks
              const extractBlocks = (
                container: HTMLElement
              ): Array<
                | HTMLElement
                | { type: 'list'; items: HTMLElement[]; listType: string }
              > => {
                const blocks: Array<
                  | HTMLElement
                  | { type: 'list'; items: HTMLElement[]; listType: string }
                > = []
                let currentListGroup: {
                  type: 'list'
                  items: HTMLElement[]
                  listType: string
                } | null = null

                const flushCurrentList = () => {
                  if (currentListGroup && currentListGroup.items.length > 0) {
                    blocks.push(currentListGroup)
                    currentListGroup = null
                  }
                }

                for (const child of Array.from(container.children)) {
                  const tagName = child.tagName.toLowerCase()

                  // If it's a table, preserve it as a single block element
                  if (tagName === 'table') {
                    flushCurrentList()
                    blocks.push(child as HTMLElement)
                  }
                  // If it's a list container, group all its items together
                  else if (tagName === 'ul' || tagName === 'ol') {
                    flushCurrentList()
                    const listItems = Array.from(
                      child.querySelectorAll('li')
                    ).map((li) => li as HTMLElement)
                    if (listItems.length > 0) {
                      blocks.push({
                        type: 'list',
                        items: listItems,
                        listType: tagName
                      })
                    }
                  }
                  // If it's a list item, check parent to group with other items from same list
                  else if (tagName === 'li') {
                    const liElement = child as HTMLElement
                    let parent = liElement.parentElement
                    let listType: string | null = null

                    while (parent && parent !== container) {
                      const parentTag = parent.tagName.toLowerCase()
                      if (parentTag === 'ul' || parentTag === 'ol') {
                        listType = parentTag
                        break
                      }
                      parent = parent.parentElement
                    }

                    if (listType) {
                      // Check if this item belongs to the current list group
                      if (
                        currentListGroup &&
                        currentListGroup.listType === listType
                      ) {
                        currentListGroup.items.push(liElement)
                      } else {
                        flushCurrentList()
                        currentListGroup = {
                          type: 'list',
                          items: [liElement],
                          listType
                        }
                      }
                    } else {
                      // Not part of a recognized list, treat as regular block
                      flushCurrentList()
                      blocks.push(liElement)
                    }
                  }
                  // For other block elements, add them directly
                  else if (
                    [
                      'h1',
                      'h2',
                      'h3',
                      'h4',
                      'h5',
                      'h6',
                      'p',
                      'blockquote',
                      'pre',
                      'div'
                    ].includes(tagName)
                  ) {
                    flushCurrentList()
                    blocks.push(child as HTMLElement)
                  }
                  // Recursively process nested containers
                  else if (child.children.length > 0) {
                    flushCurrentList()
                    const nestedBlocks = extractBlocks(child as HTMLElement)
                    blocks.push(...nestedBlocks)
                  }
                }

                flushCurrentList()
                return blocks
              }

              const blockNodes = extractBlocks(tempDiv)

              if (blockNodes.length > 0) {
                blockElements = blockNodes.flatMap((node) => {
                  // Handle list groups
                  if (
                    typeof node === 'object' &&
                    'type' in node &&
                    node.type === 'list'
                  ) {
                    const listGroup = node as {
                      type: 'list'
                      items: HTMLElement[]
                      listType: string
                    }
                    // Create a single block element that represents the entire list
                    // Combine all list items' HTML
                    const combinedHTML = `<${listGroup.listType
                      }>${listGroup.items.map((li) => li.outerHTML).join('')}</${listGroup.listType
                      }>`
                    const combinedText = listGroup.items
                      .map((li) => li.textContent || '')
                      .join('\n')

                    return [
                      {
                        html: combinedHTML,
                        text: combinedText,
                        type: 'List',
                        level: null,
                        listType: listGroup.listType,
                        listItems: listGroup.items.map((li) => ({
                          html: li.outerHTML,
                          text: li.textContent || ''
                        }))
                      }
                    ]
                  }
                  // Handle regular block elements
                  else if (node instanceof HTMLElement) {
                    const blockInfo = parseBlockType(
                      node.outerHTML,
                      node.textContent || ''
                    )
                    return [
                      {
                        html: node.outerHTML,
                        text: node.textContent || '',
                        type: blockInfo.type,
                        level: blockInfo.level ?? null,
                        listType: blockInfo.listType
                      }
                    ]
                  }
                  return []
                })
              } else {
                // If no block structure found, split by lines
                const lines = text
                  .split(/\r?\n/)
                  .filter((line) => line.trim().length > 0)
                blockElements = lines.map((line) => {
                  const blockInfo = parseBlockType('', line)
                  return {
                    html: '',
                    text: line,
                    type: blockInfo.type,
                    level: blockInfo.level ?? null
                  }
                })
              }
            } else {
              // No HTML, split plain text by lines
              const lines = text
                .split(/\r?\n/)
                .filter((line) => line.trim().length > 0)

              blockElements = lines.map((line) => {
                const blockInfo = parseBlockType('', line)
                return {
                  html: '',
                  text: line,
                  type: blockInfo.type,
                  level: blockInfo.level ?? null,
                  listType: blockInfo.listType
                }
              })
            }

            // Only handle if we have multiple blocks
            if (blockElements.length > 1) {
              event.preventDefault()

              // If there's a selection, collect blocks that will be deleted
              let blocksToDelete: number[] = []
              if (hasSelection) {
                // Find all blocks within the selection
                const selectionStart = Math.min($from.pos, $to.pos)
                const selectionEnd = Math.max($from.pos, $to.pos)

                state.doc.nodesBetween(
                  selectionStart,
                  selectionEnd,
                  (node, pos) => {
                    if (node.type.name === 'customBlock') {
                      const blockId = node.attrs.id
                      const realId = resolveBlockId(blockId)
                      if (realId !== null) {
                        blocksToDelete.push(realId)
                      }
                    }
                  }
                )

                // Remove duplicates
                blocksToDelete = [...new Set(blocksToDelete)]
              }

              // Find the document root level to insert blocks as siblings
              // Depth 1 is the document level where all customBlock nodes are siblings
              // We always insert at depth 1, after the current top-level block
              let insertPos: number = 0
              let index: number = 0

              if (hasSelection) {
                // Replace selection: find the top-level block and insert after it
                const selectionStart = Math.min($from.pos, $to.pos)
                const startResolved = state.doc.resolve(selectionStart)

                // Get index at depth 1 (document root level)
                const rootIndex = startResolved.index(1)
                // Get position after the block at depth 1
                insertPos = startResolved.after(1)
                index = rootIndex + 1
              } else {
                // Find the current top-level block and insert after it at root level
                // $from.index(1) gives us the index at document root
                // $from.after(1) gives us the position right after the current top-level block
                const rootIndex = $from.index(1)
                insertPos = $from.after(1)
                index = rootIndex + 1
              }

              // Create customBlock nodes for each block
              const nodes = blockElements.map((blockEl, i) => {
                const tempId = `temp-${Date.now()}-${i}`
                let contentNode

                // Create the appropriate content node based on type
                if (blockEl.type === 'Heading' && blockEl.level) {
                  contentNode = state.schema.nodes.heading.create(
                    { level: blockEl.level },
                    createSafeText(state.schema, blockEl.text)
                  )
                } else if (blockEl.type === 'List') {
                  // For lists, create multiple list items from the listItems array
                  const listItems = blockEl.listItems || [blockEl]
                  const listItemNodes = listItems.map((item) => {
                    return state.schema.nodes.listItem.create(
                      {},
                      state.schema.nodes.paragraph.create(
                        {},
                        createSafeText(state.schema, item.text)
                      )
                    )
                  })

                  // Use orderedList for 'ol', bulletList for 'ul' or default
                  if (blockEl.listType === 'ol') {
                    contentNode = state.schema.nodes.orderedList.create(
                      {},
                      listItemNodes
                    )
                  } else {
                    contentNode = state.schema.nodes.bulletList.create(
                      {},
                      listItemNodes
                    )
                  }
                } else if (blockEl.type === 'Table') {
                  // Parse HTML table structure
                  try {
                    const tempTableDiv = document.createElement('div')
                    tempTableDiv.innerHTML = blockEl.html || blockEl.text
                    const tableElement = tempTableDiv.querySelector('table')

                    if (tableElement) {
                      const rows: any[] = []
                      const thead = tableElement.querySelector('thead')
                      const tbody =
                        tableElement.querySelector('tbody') || tableElement

                      // Process header row if exists
                      if (thead) {
                        const headerRow = thead.querySelector('tr')
                        if (headerRow) {
                          const cells: any[] = []
                          Array.from(
                            headerRow.querySelectorAll('th, td')
                          ).forEach((cell) => {
                            const cellText = cell.textContent || ''
                            cells.push(
                              state.schema.nodes.tableHeader.create(
                                {},
                                createSafeText(state.schema, cellText)
                              )
                            )
                          })
                          if (cells.length > 0) {
                            rows.push(
                              state.schema.nodes.tableRow.create({}, cells)
                            )
                          }
                        }
                      }

                      // Process body rows
                      const bodyRows = tbody.querySelectorAll('tr')
                      bodyRows.forEach((row) => {
                        const cells: any[] = []
                        Array.from(row.querySelectorAll('td, th')).forEach(
                          (cell) => {
                            const cellText = cell.textContent || ''
                            const isHeader = cell.tagName.toLowerCase() === 'th'
                            if (isHeader) {
                              cells.push(
                                state.schema.nodes.tableHeader.create(
                                  {},
                                  createSafeText(state.schema, cellText)
                                )
                              )
                            } else {
                              cells.push(
                                state.schema.nodes.tableCell.create(
                                  {},
                                  createSafeText(state.schema, cellText)
                                )
                              )
                            }
                          }
                        )
                        if (cells.length > 0) {
                          rows.push(
                            state.schema.nodes.tableRow.create({}, cells)
                          )
                        }
                      })

                      if (rows.length > 0) {
                        contentNode = state.schema.nodes.table.create({}, rows)
                      } else {
                        // Fallback to paragraph if table parsing fails
                        contentNode = state.schema.nodes.paragraph.create(
                          {},
                          createSafeText(state.schema, blockEl.text)
                        )
                      }
                    } else {
                      // Fallback to paragraph if no table found
                      contentNode = state.schema.nodes.paragraph.create(
                        {},
                        createSafeText(state.schema, blockEl.text)
                      )
                    }
                  } catch (error) {
                    // Fallback to paragraph on error
                    contentNode = state.schema.nodes.paragraph.create(
                      {},
                      createSafeText(state.schema, blockEl.text)
                    )
                  }
                } else if (blockEl.type === 'Quote') {
                  contentNode = state.schema.nodes.blockquote.create(
                    {},
                    state.schema.nodes.paragraph.create(
                      {},
                      createSafeText(state.schema, blockEl.text)
                    )
                  )
                } else if (blockEl.type === 'Code') {
                  contentNode = state.schema.nodes.codeBlock.create(
                    {},
                    createSafeText(state.schema, blockEl.text)
                  )
                } else {
                  // Default to paragraph
                  contentNode = state.schema.nodes.paragraph.create(
                    {},
                    createSafeText(state.schema, blockEl.text)
                  )
                }

                // Create customBlockV containing the content node
                return state.schema.nodes.customBlock.create(
                  {
                    id: tempId,
                    type: blockEl.type,
                    level: blockEl.level ?? null
                  },
                  contentNode
                )
              })

              // Insert all nodes in a single transaction
              // If there's a selection, delete it first, then insert at root level after the affected block
              const tr = state.tr

              // Delete selection if present
              if (hasSelection) {
                const selectionStart = Math.min(selection.from, selection.to)
                const selectionEnd = Math.max(selection.from, selection.to)
                tr.delete(selectionStart, selectionEnd)

                // After deletion, recalculate insert position at root level
                // The deletion might have changed positions, so we need to resolve again
                const docAfterDelete = tr.doc
                const newResolved = docAfterDelete.resolve(
                  Math.min(selectionStart, docAfterDelete.content.size)
                )
                insertPos = newResolved.after(1)
                // Recalculate index after deletion
                index = newResolved.index(1) + 1
              }

              let currentPos = insertPos
              nodes.forEach((node) => {
                tr.insert(currentPos, node)
                currentPos += node.nodeSize
              })

              // Set selection after last inserted node
              tr.setSelection(TextSelection.create(tr.doc, currentPos))
              dispatch(tr.scrollIntoView())

              // Get positions for the first block
              const neighbors = blockMapper.getPrevNextPositionsForIndex(index)
              const prevId =
                index > 0 && blockMapper.orderedIds.length > index - 1
                  ? blockMapper.orderedIds[index - 1]
                  : null
              const nextId =
                blockMapper.orderedIds.length > index
                  ? blockMapper.orderedIds[index]
                  : null

              // Queue operations: bulk delete selected blocks, then bulk create new ones
              if (blocksToDelete.length > 0) {
                syncQueue.enqueue({
                  id: `bulk-delete-paste-${Date.now()}`,
                  operation: BlockOperation.BULK_DELETE,
                  blockId: 'bulk',
                  blockIds: blocksToDelete
                })
              }

              // Queue BULK_CREATE operation with proper types
              const blocks = nodes.map((node, i) => ({
                tempId: node.attrs.id,
                data: {
                  prevPosition: i === 0 ? neighbors.prevPosition : null,
                  nextPosition:
                    i === nodes.length - 1 ? neighbors.nextPosition : null,
                  prevId: i === 0 ? prevId : null,
                  nextId: i === nodes.length - 1 ? nextId : null,
                  type: blockElements[i].type,
                  level: blockElements[i].level ?? undefined,
                  content: blockElements[i].text
                }
              }))

              syncQueue.enqueue({
                id: `bulk-create-${Date.now()}`,
                operation: BlockOperation.BULK_CREATE,
                blockId: 'bulk',
                blocks
              })

              return true // Handled the paste
            }

            return false // Let default paste handling proceed
          },
          handleKeyDown(view, event) {
            const { state, dispatch } = view
            const { selection } = state
            const { $from, $to } = selection

            // 🆕 --- Handle Enter ---
            if (event.key === 'Enter') {
              const atEndOfCurrentBlock =
                $from.parentOffset === $from.parent.content.size
              // Use index of top-level block to avoid $from.after(0) which throws (no position after root)
              const atEndOfDoc =
                $from.depth >= 1 &&
                $from.index(0) === state.doc.childCount - 1

              // Find customBlock ancestor (cursor can be in paragraph -> text inside customBlock)
              let customBlockDepth: number | null = null
              for (let d = $from.depth; d > 0; d--) {
                if ($from.node(d).type.name === 'customBlock') {
                  customBlockDepth = d
                  break
                }
              }

              const inLastChildOfCustomBlock =
                customBlockDepth !== null &&
                $from.index(customBlockDepth) ===
                  $from.node(customBlockDepth).childCount - 1
              const atEndOfCustomBlock =
                customBlockDepth !== null &&
                inLastChildOfCustomBlock &&
                atEndOfCurrentBlock

              if (atEndOfCustomBlock && customBlockDepth !== null) {
                event.preventDefault()

                const posAfter = $from.after(customBlockDepth)
                const tempId = `temp-${Date.now()}`
                const emptyParagraph = state.schema.nodes.paragraph.create()
                const newNode = state.schema.nodes.customBlock.create(
                  { id: tempId },
                  emptyParagraph
                )

                const tr = state.tr.insert(posAfter, newNode)
                // +2 = inside the paragraph (after customBlock open + paragraph open) for inline content
                const newPos = posAfter + 2
                tr.setSelection(TextSelection.create(tr.doc, newPos))
                dispatch(tr.scrollIntoView())

                // 🔥 async call to backend with prev/next attrs
                createBlockOnServer(tempId, view, posAfter)

                return true // Handled: prevent default Enter
              } else if (
                atEndOfCurrentBlock &&
                atEndOfDoc &&
                customBlockDepth === null
              ) {
                // At end of document, outside customBlock → create new customBlock at end
                event.preventDefault()
                const endPos = state.doc.content.size
                const tempId = `temp-${Date.now()}`
                const emptyParagraph = state.schema.nodes.paragraph.create()
                const newNode = state.schema.nodes.customBlock.create(
                  { id: tempId },
                  emptyParagraph
                )

                const tr = state.tr.insert(endPos, newNode)
                // +2 = inside the paragraph (after customBlock open + paragraph open) for inline content
                const newPos = endPos + 2
                tr.setSelection(TextSelection.create(tr.doc, newPos))
                dispatch(tr.scrollIntoView())

                createBlockOnServer(tempId, view, endPos)

                return true // Handled: prevent default Enter
              }
            }
            return false
          }
        },
        appendTransaction(transactions, oldState, newState) {
          if (contentStore.document === null) {
            return null
          }

          const deletedBlocks: number[] = []
          const restoredBlocks: number[] = []

          // Collect all old and new customBlocks
          const oldCustomBlocks: number[] = []
          oldState.doc.descendants((node, pos) => {
            if (node.type.name === 'customBlock') {
              let block_id = node.attrs.id
              if (!isRealBlockId(node.attrs.id)) {
                block_id = resolveBlockId(node.attrs.id)
              }

              if (block_id !== null) oldCustomBlocks.push(Number(block_id))
            }
          })

          const newCustomBlocks: number[] = []
          newState.doc.descendants((node, pos) => {
            if (
              node.type.name === 'customBlock' &&
              node.attrs.id &&
              (isRealBlockId(node.attrs.id) ||
                blockMapper.getMappedData(node.attrs.id))
            ) {
              const resolved = resolveBlockId(node.attrs.id)
              if (resolved !== null) newCustomBlocks.push(Number(resolved))
            }
          })

          // 🔥 Detect deleted blocks
          for (const block of oldCustomBlocks) {
            if (!newCustomBlocks.includes(block)) deletedBlocks.push(block)
          }

          // 🔥 Detect restored blocks (undo)
          for (const block of newCustomBlocks) {
            if (!oldCustomBlocks.includes(block)) restoredBlocks.push(block)
          }

          if (deletedBlocks.length > 0) {
            syncQueue.enqueue({
              id: `bulk-delete-${Date.now()}`,
              operation: BlockOperation.BULK_DELETE,
              blockId: 'bulk',
              blockIds: deletedBlocks
            })
          }

          if (restoredBlocks.length > 0) {
            syncQueue.enqueue({
              id: `bulk-restore-${Date.now()}`,
              operation: BlockOperation.BULK_RESTORE,
              blockId: 'bulk',
              blockIds: restoredBlocks
            })
          }

          return null
        }
      })
    ]
  }
})

// ------------------------------------------------
// FilterHighlightFromHistory Extension
// Prevents highlight marks from appearing after undo/redo operations
// ------------------------------------------------
export const FilterHighlightFromHistory = Extension.create({
  name: 'filterHighlightFromHistory',

  addProseMirrorPlugins() {
    return [
      new Plugin({
        key: new PluginKey('filterHighlightFromHistory'),
        appendTransaction(transactions, oldState, newState) {
          // Check if any of the transactions are from undo/redo
          const isHistoryOperation = transactions.some(
            (tr) => tr.getMeta('undo') || tr.getMeta('redo')
          )

          if (!isHistoryOperation) return null

          // Check if there are highlight marks in the new state
          const highlightMarkType = newState.schema.marks.highlight
          if (!highlightMarkType) return null

          let hasHighlights = false
          newState.doc.descendants((node) => {
            if (node.isText && node.marks.length > 0) {
              if (node.marks.some((mark) => mark.type === highlightMarkType)) {
                hasHighlights = true
                return false // Stop traversing
              }
            }
          })

          // If highlights exist after undo/redo, remove them immediately
          if (hasHighlights) {
            const tr = newState.tr
            newState.doc.descendants((node, pos) => {
              if (node.isText && node.marks.length > 0) {
                const hasHighlight = node.marks.some(
                  (mark) => mark.type === highlightMarkType
                )
                if (hasHighlight) {
                  tr.removeMark(pos, pos + node.nodeSize, highlightMarkType)
                }
              }
            })

            // Mark this transaction to not be added to history
            tr.setMeta('addToHistory', false)
            return tr
          }

          return null
        }
      })
    ]
  }
})

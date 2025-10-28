import { Node } from '@tiptap/core'
import type { NodeViewRenderer, NodeViewRendererProps } from '@tiptap/core'
import { Plugin, PluginKey, TextSelection } from 'prosemirror-state'
import { keymap } from 'prosemirror-keymap'
import { Extension, type Command } from '@tiptap/core'
import debounce from 'lodash-es/throttle'
import { customMarkdownSerializer } from './CustomMarkdownSerializer'
import { DocumentService } from '~/services/documentService'
import { useContentStore } from '~/store/content'
import { useBlockMapperStore } from '~/store/blockMapper'
import type { EditorView } from 'prosemirror-view'

const contentStore = useContentStore()
const blockMapper = useBlockMapperStore()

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
    return ({ node }) => {
      const sendToBackend = debounce(
        async (markdown: string, firstChildTag?: string) => {
          const document_id = contentStore.document?.id
          const block_id = node.attrs.id

          const type = getTagName(firstChildTag ?? node.attrs.type)

          const payload = {
            level: Number(node.attrs.level) ?? undefined,
            type: type,
            target_id: Number(node.attrs.target_id) ?? undefined,
            content: markdown
          }

          if (document_id && isRealBlockId(block_id)) {
            await DocumentService.updateContentDocumentContent(
              document_id,
              Number(block_id),
              payload
            )
          } else if (document_id && blockMapper.getMappedData(block_id)) {
            const mapped_id = blockMapper.getMappedData(block_id)?.id
            if (mapped_id) {
              await DocumentService.updateContentDocumentContent(
                document_id,
                mapped_id,
                payload
              )
            }
          }
        },
        1000,
        { leading: false, trailing: true }
      )

      return {
        update: (updatedNode) => {
          if (updatedNode.type.name === this.name) {
            const markdown = customMarkdownSerializer.serialize(updatedNode)
            const firstChildTag = updatedNode.content?.content?.[0]?.type.name
            sendToBackend(markdown, firstChildTag)
          }
          return true
        }
      }
    }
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
    const document_id = contentStore.document?.id
    if (!document_id) return

    const { state, dispatch } = view
    const $pos = state.doc.resolve(pos)

    // 🔎 Find previous and next blocks
    let prevBlock: any = null
    let nextBlock: any = null

    const parent = $pos.parent
    const index = $pos.index()

    if (index > 0) {
      const prevNode = parent.child(index - 1)
      if (prevNode.type.name === 'customBlock') {
        prevBlock = prevNode
      }
    }

    if (index < parent.childCount - 1) {
      const nextNode = parent.child(index + 1)
      if (nextNode.type.name === 'customBlock') {
        nextBlock = nextNode
      }
    }

    // 📨 Call backend with prev/next context
    const payload = {
      prev_position: prevBlock ? prevBlock.attrs.position : undefined,
      next_position: nextBlock ? nextBlock.attrs.position : undefined,
      type: 'Paragraph',
      content: ''
    }

    const response = await DocumentService.createContentDocumentContent(
      document_id,
      payload
    )
    // 🧠 Store mapping instead of mutating node
    blockMapper.setMapping(String(tempId), {
      id: response.id,
      position: response.position ?? null,
      type: response.type ?? null,
      level: response.level ?? null,
      target_id: response.target_id ?? null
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
          handleKeyDown(view, event) {
            const { state, dispatch } = view
            const { selection } = state
            const { $from, $to } = selection

            // 🆕 --- Handle Enter ---
            if (event.key === 'Enter') {
              const parentBlock = $from.node($from.depth - 1)
              if (parentBlock.type.name === 'customBlock') {
                const atEnd = $from.parentOffset === $from.parent.content.size
                if (atEnd) {
                  event.preventDefault()

                  const posAfter = $from.after($from.depth - 1)
                  const tempId = `temp-${Date.now()}`
                  const newNode = state.schema.nodes.customBlock.create({
                    id: tempId
                  })

                  const tr = state.tr.insert(posAfter, newNode)
                  const newPos = posAfter + 1
                  tr.setSelection(TextSelection.create(tr.doc, newPos))
                  dispatch(tr.scrollIntoView())

                  // 🔥 async call to backend with prev/next attrs
                  createBlockOnServer(tempId, view, posAfter)

                  return false
                }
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
            DocumentService.deleteMultiContentBlocks(
              contentStore.document.id,
              deletedBlocks
            )
          }

          if (restoredBlocks.length > 0) {
            DocumentService.restoreMultiContentBlocks(
              contentStore.document.id,
              restoredBlocks
            )
          }

          return null
        }
      })
    ]
  }
})

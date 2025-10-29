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
export const CustomBlockV2 = Node.create({
  name: 'customBlockV2',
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
        class: 'customBlockV2 relative pl-12'
      },
      0
    ]
  },

  addNodeView() {
    return (({ node }: NodeViewRendererProps) => {
      const sendToQueue = debounce(
        (markdown: string, firstChildTag?: string) => {
          const block_id = node.attrs.id
          console.log(block_id)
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
export const PreventRootBlockDeleteV2 = Extension.create({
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
            if (node.type.name === 'customBlockV2') {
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
              if (parentBlock.type.name === 'customBlockV2') {
                const atEnd = $from.parentOffset === $from.parent.content.size
                if (atEnd) {
                  event.preventDefault()

                  const posAfter = $from.after($from.depth - 1)
                  const tempId = `temp-${Date.now()}`
                  const newNode = state.schema.nodes.customBlockV2.create({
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
            if (node.type.name === 'customBlockV2') {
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
              node.type.name === 'customBlockV2' &&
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
            console.log('deletedBlocks', deletedBlocks)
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

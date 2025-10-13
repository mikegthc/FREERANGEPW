import { Node } from '@tiptap/core'
import { Plugin, PluginKey, TextSelection } from 'prosemirror-state'
import { keymap } from 'prosemirror-keymap'
import { Extension, type Command } from '@tiptap/core'
import debounce from 'lodash-es/throttle'
import { customMarkdownSerializer } from './CustomMarkdownSerializer'
import { DocumentService } from '~/services/documentService'
import { useContentStore } from '~/store/content'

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
      level: { default: null }
    }
  },

  parseHTML() {
    return [{ tag: 'div[data-block-id]' }]
  },

  renderHTML({ HTMLAttributes }) {
    return [
      'div',
      {
        ...HTMLAttributes,
        'data-block-id': HTMLAttributes.id,
        class: 'customBlock relative pl-12'
      },
      0
    ]
  },

  addNodeView() {
    return ({ node }) => {
      const contentStore = useContentStore()

      const sendToBackend = debounce(
        async (markdown: string, firstChildTag?: string) => {
          const document_id = contentStore.document?.id
          const block_id = node.attrs.id

          const payload = {
            position: node.attrs.position,
            level: node.attrs.level ?? undefined,
            type: node.attrs.type,
            content: markdown
          }

          if (document_id && block_id && typeof block_id === 'number') {
            await DocumentService.updateContentDocumentContent(
              document_id,
              block_id,
              payload
            )
          }
        },
        1000,
        { leading: false, trailing: true }
      )

      return {
        update: (updatedNode) => {
          if (updatedNode.type.name === this.name) {
            const markdown = customMarkdownSerializer.serialize(updatedNode)
            const firstChildTag = updatedNode.content?.content?.[0]?.type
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
async function createBlockOnServer(tempId, view, pos: number) {
  console.log('create block')
  try {
    const contentStore = useContentStore()
    const document_id = contentStore.document?.id
    if (!document_id) return

    const { state, dispatch } = view
    const $pos = state.doc.resolve(pos)

    // 🔎 Find previous and next blocks
    let prevBlock = null
    let nextBlock = null

    // Traverse up one level to the parent
    const parent = $pos.parent
    const index = $pos.index()

    if (index > 0) {
      const prevNode = parent.child(index - 1)
      if (prevNode.type.name === 'customBlock') {
        prevBlock = prevNode
      }
    }

    console.log(parent.child(index + 1))
    if (index < parent.childCount - 1) {
      const nextNode = parent.child(index + 1)
      if (nextNode.type.name === 'customBlock') {
        nextBlock = nextNode
      }
    }

    // 📨 Call backend with prev/next context
    const payload = {
      prev_position: prevBlock.attrs.position,
      next_position: nextBlock.attrs.position ?? undefined,
      type: 'paragraph',
      content: ''
    }

    const response = await DocumentService.createContentDocumentContent(
      document_id,
      payload
    )

    // 🧠 Replace temp block with real data
    const tr = state.tr
    state.doc.descendants((node, nodePos) => {
      if (node.type.name === 'customBlock' && node.attrs.id === tempId) {
        const newAttrs = {
          ...node.attrs,
          id: response.id,
          position: response.position,
          type: response.type,
          level: response.level
        }
        tr.setNodeMarkup(nodePos, undefined, newAttrs)
      }
    })
    dispatch(tr)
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
        key: new PluginKey('preventRootBlockDelete'),
        props: {
          handleKeyDown(view, event) {
            const { state, dispatch } = view
            const { selection } = state
            const { $from, $to } = selection

            // --- Prevent editing across multiple customBlocks ---
            if (selection && !selection.empty) {
              const fromBlock = $from.node($from.depth - 1)
              const toBlock = $to.node($to.depth - 1)
              if (
                fromBlock !== toBlock &&
                (fromBlock.type.name === 'customBlock' ||
                  toBlock.type.name === 'customBlock')
              ) {
                if (
                  event.key.length === 1 ||
                  event.key === 'Enter' ||
                  event.key === 'Tab'
                ) {
                  return true
                }
              }
            }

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

            // --- Handle Backspace/Delete ---
            if (event.key !== 'Backspace' && event.key !== 'Delete')
              return false

            if (!selection.empty) {
              const fromBlock = $from.node($from.depth - 1)
              const toBlock = $to.node($to.depth - 1)

              if (
                fromBlock !== toBlock &&
                (fromBlock.type.name === 'customBlock' ||
                  toBlock.type.name === 'customBlock')
              ) {
                console.log('error message for delete (CASE 1)')
                return true
              }
              return false
            }

            const parentBlock = $from.node($from.depth - 1)
            if (parentBlock.type.name !== 'customBlock') return false

            const atStart =
              event.key === 'Backspace' && $from.parentOffset === 0
            const atEnd =
              event.key === 'Delete' &&
              $from.parentOffset === $from.parent.nodeSize - 2

            if (atStart || atEnd) {
              console.log('error message for delete (case2)')
              return true
            }

            return false
          },

          handlePaste(view, event) {
            const { state } = view
            const { selection } = state
            const { $from, $to } = selection

            if (!selection.empty) {
              const fromBlock = $from.node($from.depth - 1)
              const toBlock = $to.node($to.depth - 1)

              if (
                fromBlock !== toBlock &&
                (fromBlock.type.name === 'customBlock' ||
                  toBlock.type.name === 'customBlock')
              ) {
                console.log('paste error')
                return true
              }
            }
            return false
          }
        }
      }),

      keymap({
        'Mod-x': (state, dispatch, view) => {
          const { selection } = state
          const { $from, $to } = selection

          if (!selection.empty) {
            const fromBlock = $from.node($from.depth - 1)
            const toBlock = $to.node($to.depth - 1)
            if (
              fromBlock.type.name === 'customBlock' ||
              toBlock.type.name === 'customBlock'
            ) {
              console.log('error message for cut')
              return true
            }
          }
          return false
        }
      })
    ]
  }
})

import { Node, type RawCommands } from '@tiptap/core'
import { Plugin, PluginKey } from 'prosemirror-state'
import { keymap } from 'prosemirror-keymap'
import { Extension, type Command } from '@tiptap/core'

declare module '@tiptap/core' {
  interface Commands<ReturnType> {
    preventCustomBlockDelete: {
      deleteCustomBlock: () => ReturnType
    }
  }
}

export const CustomBlock = Node.create({
  name: 'customBlock',
  content: 'block+', // Can contain any block-level node
  group: 'block', // It's a block-level element itself

  addAttributes() {
    return {
      id: {
        default: null
      },
      position: {
        default: null
      },
      type: {
        default: null
      },
      level: {
        default: null
      }
    }
  },

  parseHTML() {
    return [{ tag: 'div[data-block-id]' }]
  },

  renderHTML({ HTMLAttributes }) {
    console.log(HTMLAttributes)
    return [
      'div',
      {
        ...HTMLAttributes,
        'data-block-id': HTMLAttributes.id,
        class: 'relative pl-12'
      },
      ['div', {}, 0],
      [
        'div',
        { class: 'absolute left-0 top-2 text-zinc-500 text-sm' },
        tagnameMapper(HTMLAttributes)
      ]
    ]
  }
})

export const PreventRootBlockDelete = Extension.create({
  name: 'preventRootBlockDelete',

  addCommands(): Partial<any> {
    return {
      deleteCustomBlock:
        (): Command =>
        ({ state, dispatch }) => {
          const { selection, tr } = state
          const { $from } = selection

          // Find the closest CustomBlock node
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
            const { state } = view
            const { selection } = state
            const { $from, $to } = selection

            // --- Block typing over multiple customBlock ---
            if (selection && !selection.empty) {
              const fromBlock = $from.node($from.depth - 1)
              const toBlock = $to.node($to.depth - 1)

              if (
                fromBlock !== toBlock &&
                (fromBlock.type.name === 'customBlock' ||
                  toBlock.type.name === 'customBlock')
              ) {
                if (
                  event.key.length === 1 || // normal character
                  event.key === 'Enter' ||
                  event.key === 'Tab'
                ) {
                  return true
                }
              }
            }

            if (event.key !== 'Backspace' && event.key !== 'Delete') {
              return false
            }

            if (!selection.empty) {
              const fromBlock = $from.node($from.depth - 1)
              const toBlock = $to.node($to.depth - 1)

              // CASE 1: selection spans across text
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

            // CASE 2: single cursor position inside CustomBlock
            const parentBlock = $from.node($from.depth - 1)
            if (parentBlock.type.name !== 'customBlock') {
              return false
            }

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
          console.log('modx')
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

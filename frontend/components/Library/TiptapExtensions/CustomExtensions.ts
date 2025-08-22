import { mergeAttributes, Node } from '@tiptap/core'
import { Plugin, PluginKey } from 'prosemirror-state'

import { Extension } from '@tiptap/core'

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
      }
    }
  },

  parseHTML() {
    return [{ tag: 'div[data-block-id]' }] // Using a data attribute is a good practice
  },

  renderHTML({ HTMLAttributes }) {
    return [
      'div',
      {
        ...HTMLAttributes,
        'data-block-id': HTMLAttributes.id
      },
      0
    ]
  }
})

export const PreventRootBlockDelete = Extension.create({
  name: 'preventRootBlockDelete',

  addProseMirrorPlugins() {
    return [
      new Plugin({
        key: new PluginKey('preventRootBlockDelete'),
        props: {
          handleKeyDown(view, event) {
            const { state } = view
            const { selection } = state
            const { $from, $to } = selection

            if (event.key !== 'Backspace' && event.key !== 'Delete') {
              return false
            }

            if (!selection.empty) {
              const fromBlock = $from.node($from.depth - 1)
              const toBlock = $to.node($to.depth - 1)

              // If selection starts and ends inside CustomBlock(s) → block deletion
              if (
                fromBlock.type.name === 'customBlock' ||
                toBlock.type.name === 'customBlock'
              ) {
                return true
              }
              return false
            }

            // CASE 2: single cursor position inside CustomBlock
            const parentBlock = $from.node($from.depth - 1)
            if (parentBlock.type.name !== 'CustomBlock') {
              return false
            }

            const atStart =
              event.key === 'Backspace' && $from.parentOffset === 0
            const atEnd =
              event.key === 'Delete' &&
              $from.parentOffset === $from.parent.nodeSize - 2

            if (atStart || atEnd) {
              return true
            }

            return false
          }
        }
      })
    ]
  }
})

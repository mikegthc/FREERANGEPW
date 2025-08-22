import { mergeAttributes, Node } from '@tiptap/core'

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

import { mergeAttributes, Node } from '@tiptap/core'

export const CustomParagraph = Node.create({
  name: 'customParagraph',
  content: 'inline*', // The content inside the node
  group: 'block', // It's a block-level element

  // Define the attributes that will be handled
  addAttributes() {
    return {
      id: {
        default: null
      }
    }
  },

  // This is how ProseMirror will handle the data coming from JSON
  // It checks the node type and attributes
  parseHTML() {
    return [{ tag: 'p' }]
  },

  // This defines the HTML that will be rendered in the editor
  renderHTML({ HTMLAttributes }) {
    return ['p', mergeAttributes(HTMLAttributes), 0]
  }
})

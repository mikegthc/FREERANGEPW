import { schema as markdownSchema } from 'prosemirror-markdown'
import { Schema } from 'prosemirror-model'

// Create a new schema based on the default one
export const customSchema = new Schema({
  nodes: markdownSchema.spec.nodes.append({
    paragraph: {
      content: 'inline*',
      group: 'block',
      attrs: {
        id: { default: null } // Add the id attribute here
      },
      parseDOM: [{ tag: 'p' }],
      toDOM: (node) => ['p', { id: node.attrs.id }, 0]
    },
    heading: {
      content: 'inline*',
      group: 'block',
      attrs: {
        level: { default: 1 },
        id: { default: null } // Add the id attribute here
      },
      toDOM: (node) => ['h' + node.attrs.level, { id: node.attrs.id }, 0],
      parseDOM: [
        { tag: 'h1', attrs: { level: 1 } },
        { tag: 'h2', attrs: { level: 2 } }
      ]
    }
  }),
  marks: markdownSchema.spec.marks
})

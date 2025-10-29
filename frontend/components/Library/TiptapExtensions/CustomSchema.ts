import { schema as markdownSchema } from 'prosemirror-markdown'
import { Schema } from 'prosemirror-model'

export const customSchema = new Schema({
  nodes: markdownSchema.spec.nodes.append({
    customBlockV2: {
      content: 'block+',
      group: 'block',
      attrs: {
        id: { default: null },
        position: { default: null },
        type: { default: null },
        level: { default: null },
        target_id: { default: null }
      },
      parseDOM: [{ tag: 'div[data-block-id]' }],
      toDOM: (node) => ['div', { 'data-block-id': node.attrs.id }, 0]
    }
  }),
  marks: markdownSchema.spec.marks
})

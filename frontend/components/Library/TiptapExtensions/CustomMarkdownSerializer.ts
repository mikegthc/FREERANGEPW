import {
  defaultMarkdownSerializer,
  MarkdownSerializer
} from 'prosemirror-markdown'

export const customMarkdownSerializer = new MarkdownSerializer(
  {
    ...defaultMarkdownSerializer.nodes,
    bulletList: (state, node) => {
      state.renderList(node, '  ', () => state.write('* '))
    },
    orderedList: (state, node) => {
      const start = node.attrs.order || 1
      let i = start
      state.renderList(node, '   ', () => {
        state.write(i + '. ')
        i++
      })
    },
    listItem: (state, node) => state.renderContent(node)
  },
  {
    ...defaultMarkdownSerializer.marks,
    italic: {
      open: '*',
      close: '*',
      mixable: true,
      expelEnclosingWhitespace: true
    },
    bold: {
      open: '**',
      close: '**',
      mixable: true,
      expelEnclosingWhitespace: true
    }
  }
)

console.log(customMarkdownSerializer)

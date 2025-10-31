import {
  defaultMarkdownSerializer,
  MarkdownSerializer
} from 'prosemirror-markdown'

export const customMarkdownSerializer = new MarkdownSerializer(
  {
    ...defaultMarkdownSerializer.nodes,
    customBlock: (state, node) => {
      // For customBlock, just render its content (skip the wrapper)
      state.renderContent(node)
    },
    imageBlock: (state, node) => {
      const src = node.attrs.src || ''
      const alt = node.attrs.name || node.attrs.alt || ''
      const title = node.attrs.title || ''
      const titlePart = title ? ` "${state.esc(title)}"` : ''
      state.write(`![${state.esc(alt)}](${state.esc(src)}${titlePart})`)
    },
    bulletList: (state, node) => {
      state.renderList(node, '  ', () => '* ')
    },
    orderedList: (state, node) => {
      const start = node.attrs.order || 1
      let i = start
      state.renderList(node, '   ', () => {
        const result = i + '. '
        i++
        return result
      })
    },
    listItem: (state, node) => state.renderContent(node),
    hardBreak: (state, node) => {
      state.write('  \n')
    },
    table: (state, node) => {
      state.write('\n')
      state.renderContent(node)
      state.write('\n')
    },
    tableRow: (state, node) => {
      state.write('| ')
      state.renderContent(node)
      state.write(' |\n')
    },
    tableCell: (state, node) => {
      state.renderContent(node)
      state.write(' | ')
    },
    tableHeader: (state, node) => {
      state.renderContent(node)
      state.write(' | ')
    }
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

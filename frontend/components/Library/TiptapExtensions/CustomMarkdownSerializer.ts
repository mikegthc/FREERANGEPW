import {
  defaultMarkdownSerializer,
  MarkdownSerializer
} from 'prosemirror-markdown'

// Custom serializer for table cell content that properly serializes without escaping markdown
function serializeTableCellContent(state: any, node: any): string {
  // Create a buffer to capture serialized content
  const buffer: string[] = []
  const cellState = {
    ...state,
    write: (text: string) => {
      buffer.push(text)
    },
    // Override esc to not escape markdown syntax in table cells
    esc: (str: string) => {
      // Don't escape markdown syntax - we want to preserve it
      return str
    }
  }

  // Serialize each child block in the cell
  node.forEach((child: any) => {
    if (child.type.name === 'paragraph') {
      // Serialize paragraph with inline content
      serializeInlineContent(cellState, child, buffer)
    } else if (child.type.name === 'heading') {
      // Serialize heading
      const level = child.attrs.level || 1
      serializeInlineContent(cellState, child, buffer, `${'#'.repeat(level)} `)
    } else if (child.type.name === 'bulletList') {
      // Serialize bullet list
      child.forEach((item: any) => {
        buffer.push('- ')
        serializeInlineContent(cellState, item, buffer)
        buffer.push('<br>')
      })
    } else if (child.type.name === 'orderedList') {
      // Serialize ordered list
      let index = 1
      child.forEach((item: any) => {
        buffer.push(`${index}. `)
        serializeInlineContent(cellState, item, buffer)
        buffer.push('<br>')
        index++
      })
    } else if (child.type.name === 'hardBreak') {
      buffer.push('<br>')
    } else {
      // Fallback: serialize any other content
      serializeInlineContent(cellState, child, buffer)
    }
  })

  // Join and clean up - replace actual newlines with <br> to keep cells on one line
  return buffer.join('').replace(/\n/g, '<br>')
}

// Helper to serialize inline content (text with marks)
function serializeInlineContent(
  state: any,
  node: any,
  buffer: string[],
  prefix = ''
) {
  if (prefix) buffer.push(prefix)

  node.forEach((child: any) => {
    if (child.isText) {
      let text = child.text
      // Apply marks to text in correct order (links wrap other marks)
      if (child.marks && child.marks.length > 0) {
        // Separate link marks from formatting marks
        // Filter out highlight mark as it's UI-only and should not be serialized
        const linkMark = child.marks.find((m: any) => m.type.name === 'link')
        const formatMarks = child.marks.filter(
          (m: any) => m.type.name !== 'link' && m.type.name !== 'highlight'
        )

        // Apply formatting marks first (bold, italic)
        formatMarks.forEach((mark: any) => {
          if (mark.type.name === 'bold') {
            text = `**${text}**`
          } else if (mark.type.name === 'italic') {
            text = `*${text}*`
          }
        })

        // Apply link mark last (wraps everything)
        if (linkMark) {
          text = `[${text}](${linkMark.attrs.href})`
        }
      }
      buffer.push(text)
    } else if (child.type.name === 'hardBreak') {
      buffer.push('<br>')
    } else {
      // Recursively serialize nested content
      serializeInlineContent(state, child, buffer)
    }
  })
}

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
      // Use custom serialization that doesn't escape markdown
      const cellContent = serializeTableCellContent(state, node)
      state.write(cellContent)
      state.write(' | ')
    },
    tableHeader: (state, node) => {
      // Use custom serialization that doesn't escape markdown
      const cellContent = serializeTableCellContent(state, node)
      state.write(cellContent)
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
    },
    highlight: {
      // Highlight mark is stripped during markdown serialization (UI-only)
      open: '',
      close: '',
      mixable: true,
      expelEnclosingWhitespace: false
    }
  }
)

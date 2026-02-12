import MarkdownIt from 'markdown-it'
import type { ContentBlock } from '~/types/content'

// Configure markdown-it for better image support
const md = new MarkdownIt({
  html: true, // Allow HTML tags
  linkify: true, // Autoconvert URL-like text to links
  typographer: true // Enable some language-neutral replacement + quotes beautification
})

// Debug: Log all tokens to see what's being parsed
const originalParse = md.parse
md.parse = function (src, env) {
  const tokens = originalParse.call(this, src, env)
  return tokens
}

// Simple image converter function
function convertImagesToHtml(content: string): string {
  // Match ![alt](url) pattern
  const imageRegex = /!\[([^\]]*)\]\(([^)]+)\)/g
  const matches = content.match(imageRegex)

  return content.replace(imageRegex, (match, alt, url) => {
    return `<img src="${url}" alt="${alt}" class="editor-image" />`
  })
}

// Helper function to render markdown and clean up for table cells
// Removes outer paragraph wrappers since table cells can contain block elements
function renderMarkdownForCell(content: string): string {
  const cellWithImages = convertImagesToHtml(content)
  const rendered = md.render(cellWithImages)

  // Remove outer <p> tags if the content is wrapped in them
  // This allows block elements like headings to be rendered directly in cells
  const trimmed = rendered.trim()
  if (trimmed.startsWith('<p>') && trimmed.endsWith('</p>')) {
    // Check if there's only one paragraph wrapper
    const innerContent = trimmed.slice(3, -4).trim()
    // Only remove if it's a simple paragraph wrapper (not multiple paragraphs)
    if (!innerContent.includes('</p>') && !innerContent.includes('<p>')) {
      return innerContent
    }
  }

  return trimmed
}

// Custom table parser for your specific format
function parseCustomTable(markdownContent: string): string {
  const lines = markdownContent.split('\n').filter((line) => line.trim())

  if (lines.length < 2) {
    // Not enough lines for a table
    return md.render(markdownContent)
  }

  // Try to detect if this is a table by looking for pipe characters
  const hasPipes = lines.some((line) => line.includes('|'))
  if (!hasPipes) {
    return md.render(markdownContent)
  }

  // Parse the table
  const rows: string[][] = []

  for (const line of lines) {
    if (line.includes('|')) {
      // Split by pipe and clean up
      let cells = line
        .split('|')
        .map((cell) => cell.trim())
      // Strip leading/trailing empty segments from outer pipes (| col1 | col2 | col3 |)
      if (cells.length > 1 && cells[0] === '' && cells[cells.length - 1] === '') {
        cells = cells.slice(1, -1)
      }
      if (cells.length > 0) {
        rows.push(cells)
      }
    }
  }

  if (rows.length < 2) {
    // Not enough rows for a table
    return md.render(markdownContent)
  }

  // Generate HTML table
  let html = '<table>\n'

  // First row as header
  if (rows.length > 0) {
    html += '  <thead>\n    <tr>\n'
    rows[0].forEach((cell) => {
      const parsedCell =
        cell === '' ? '<p></p>' : renderMarkdownForCell(cell)
      html += `      <th>${parsedCell}</th>\n`
    })
    html += '    </tr>\n  </thead>\n'
  }

  // Rest as body
  if (rows.length > 1) {
    html += '  <tbody>\n'
    for (let i = 1; i < rows.length; i++) {
      html += '    <tr>\n'
      rows[i].forEach((cell) => {
        const parsedCell =
          cell === '' ? '<p></p>' : renderMarkdownForCell(cell)
        html += `      <td>${parsedCell}</td>\n`
      })
      html += '    </tr>\n'
    }
    html += '  </tbody>\n'
  }

  html += '</table>'

  return html
}

// Convert a single JSON block to HTML with customBlock attributes
function convertBlockToHtml(block: ContentBlock): string {
  let content = ''

  if (block.type === 'Table' && block.content) {
    // Use custom table parser for your specific format
    content = parseCustomTable(block.content)
  } else if (block.content) {
    // First convert images manually, then parse with markdown-it
    const contentWithImages = convertImagesToHtml(block.content)
    content = md.render(contentWithImages)
  }

  // Wrap in customBlock div with all attributes
  return `<div data-block-id="${block.id}" data-position="${block.position
    }" data-type="${block.type}" data-level="${block.level || ''
    }" data-target-id="${block.target_id || ''}">${content}</div>`
}

// Convert whole JSON array or single block to HTML
export function convertJsonToTiptap(
  jsonArray: ContentBlock[] | ContentBlock
): string {
  const blocks = Array.isArray(jsonArray) ? jsonArray : [jsonArray]
  let htmlContent = ''

  blocks.forEach((block) => {
    if (['Heading', 'Paragraph', 'List', 'Table'].includes(block.type)) {
      htmlContent += convertBlockToHtml(block)
    }
  })

  return htmlContent
}

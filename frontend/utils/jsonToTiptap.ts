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
  console.log(
    'Markdown-it tokens:',
    tokens.filter((token) => token.type === 'image')
  )
  return tokens
}

// Simple image converter function
function convertImagesToHtml(content: string): string {
  console.log('Input content for image conversion:', content)

  // Match ![alt](url) pattern
  const imageRegex = /!\[([^\]]*)\]\(([^)]+)\)/g
  const matches = content.match(imageRegex)
  console.log('Regex matches found:', matches)

  return content.replace(imageRegex, (match, alt, url) => {
    console.log('Found image:', { alt, url })
    return `<img src="${url}" alt="${alt}" class="editor-image" />`
  })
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
      const cells = line
        .split('|')
        .map((cell) => cell.trim())
        .filter((cell) => cell !== '') // Remove empty cells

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
      html += `      <th>${cell}</th>\n`
    })
    html += '    </tr>\n  </thead>\n'
  }

  // Rest as body
  if (rows.length > 1) {
    html += '  <tbody>\n'
    for (let i = 1; i < rows.length; i++) {
      html += '    <tr>\n'
      rows[i].forEach((cell) => {
        html += `      <td>${cell}</td>\n`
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
    console.log('Block type:', block.type)
    console.log('Block content:', block.content)
    console.log('Content with images:', contentWithImages)
    console.log('Final parsed content:', content)
  }

  // Wrap in customBlock div with all attributes
  return `<div data-block-id="${block.id}" data-position="${
    block.position
  }" data-type="${block.type}" data-level="${
    block.level || ''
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

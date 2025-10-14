import { marked } from 'marked'
import type { ContentBlock } from '~/types/content'

// Convert a single JSON block to HTML with customBlock attributes
function convertBlockToHtml(block: ContentBlock): string {
  let content = ''

  if (block.type === 'Table' && block.content) {
    // Use marked to parse table markdown to HTML
    content = marked.parse(block.content) as string
  } else if (block.content) {
    // Use marked to parse other markdown content to HTML
    content = marked.parse(block.content) as string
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

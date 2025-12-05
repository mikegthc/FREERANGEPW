import type { Editor } from '@tiptap/vue-3'
import { toHTML } from './markdown'
import { TextSelection } from '@tiptap/pm/state'
import type { Node } from '@tiptap/pm/model'
import { useBlockMapperStore } from '~/store/blockMapper'
import { BlockSyncService } from '~/services/blockSyncService'
import { getTextContent } from './markdown'

/**
 * Content type for editor insertion
 */
export type ContentType = 'text' | 'markdown' | 'html'

/**
 * Represents a parsed markdown block
 */
interface MarkdownBlock {
  type: 'heading' | 'paragraph' | 'list'
  level?: number // For headings (1-6)
  content: string // Raw markdown content
  html: string // Converted HTML content
}

/**
 * Transforms plain text content for insertion
 * @param content - Plain text content
 * @returns The content as-is (plain text)
 */
export function transformTextContent(content: string): string {
  return content
}

/**
 * Parses markdown content into separate blocks
 * @param markdown - Markdown content
 * @returns Array of parsed blocks
 */
export function parseMarkdownIntoBlocks(markdown: string): MarkdownBlock[] {
  const blocks: MarkdownBlock[] = []

  // Normalize literal \n characters to actual newlines
  let normalizedMarkdown = markdown.replace(/\\n/g, '\n')

  // Clean up blank lines with only whitespace (prevents unwanted line breaks)
  // This handles cases like "\n    \n" which can create breaks in list items
  normalizedMarkdown = normalizedMarkdown.replace(/\n[ \t]+\n/g, '\n\n')

  // Also clean up multiple consecutive newlines to prevent extra breaks
  normalizedMarkdown = normalizedMarkdown.replace(/\n{3,}/g, '\n\n')

  // If no newlines exist, try to split by patterns that indicate block boundaries
  if (!normalizedMarkdown.includes('\n')) {
    // Split on patterns like **1., **2., *1., *2., etc.
    // Also split headings from content - headings end before ** or *
    normalizedMarkdown = normalizedMarkdown
      // Insert newline before any heading markers (#{1,6} ) not preceded by a newline
      .replace(/([^\n])(#{1,6}\s+)/g, '$1\n\n$2')
      // Split headings from content - add newline after heading before ** or *
      .replace(/(#{1,6}\s+[^*\n]+)(\*\*|\*)/g, '$1\n\n$2')
      // Split question blocks (ending with **) from answer text
      .replace(/(\*\*[^*]+\*\*)([^*\n])/g, '$1\n\n$2')
      // Add newline before numbered items with ** or * (but not if already after a newline)
      .replace(/([^\n])(\*\*|\*)(\d+\.)/g, '$1\n\n$2$3')
      // Clean up multiple newlines
      .replace(/\n{3,}/g, '\n\n')
      .trim()
  }

  // Split by double newlines to separate blocks
  const sections = normalizedMarkdown
    .split(/\n\n+/)
    .map((s) => s.trim())
    .filter((section) => section && !/^#+\s*$/.test(section))

  for (const section of sections) {
    const trimmed = section.trim()
    if (!trimmed) continue

    const lines = trimmed.split('\n')
    const firstLine = lines[0]

    // Check for heading (starts with #)
    const headingMatch = firstLine.match(/^(#{1,6})\s+(.+?)(?:\*\*|\*|\n|$)/)
    if (headingMatch) {
      const level = headingMatch[1].length
      const headingText = headingMatch[2].trim()
      const fullHeading = `${headingMatch[1]} ${headingText}`

      // Extract just the heading text (without the content that follows)
      let headingEndIndex = firstLine.indexOf(headingText) + headingText.length

      // If there's more content after the heading on the same line
      if (headingEndIndex < firstLine.length) {
        const remainingOnLine = firstLine.substring(headingEndIndex).trim()

        // Add the heading as a separate block
        blocks.push({
          type: 'heading',
          level,
          content: fullHeading,
          html: toHTML(fullHeading)
        })

        // Process remaining content
        let remainingContent = remainingOnLine
        if (lines.length > 1) {
          remainingContent = remainingOnLine + '\n' + lines.slice(1).join('\n')
        }

        if (remainingContent.trim()) {
          const remainingBlocks = parseMarkdownIntoBlocks(
            remainingContent.trim()
          )
          blocks.push(...remainingBlocks)
        }
      } else if (lines.length > 1) {
        // Heading on its own line, content follows on next lines
        blocks.push({
          type: 'heading',
          level,
          content: fullHeading,
          html: toHTML(fullHeading)
        })

        // Process the remaining content
        const remainingContent = lines.slice(1).join('\n').trim()
        if (remainingContent) {
          const remainingBlocks = parseMarkdownIntoBlocks(remainingContent)
          blocks.push(...remainingBlocks)
        }
      } else {
        // Just a heading by itself
        blocks.push({
          type: 'heading',
          level,
          content: fullHeading,
          html: toHTML(fullHeading)
        })
      }
      continue
    }

    // Check for list (starts with - or number)
    const listMatch = firstLine.match(/^(\s*)([-*+]|\d+\.)\s+(.+)$/)
    if (listMatch) {
      // Collect all list items (lines that continue the list)
      const listItems: string[] = []
      let i = 0
      while (i < lines.length) {
        const line = lines[i]
        const itemMatch = line.match(/^(\s*)([-*+]|\d+\.)\s+(.+)$/)
        if (itemMatch) {
          listItems.push(line)
        } else if (line.trim() && listItems.length > 0) {
          // Continuation of previous list item (skip blank lines)
          listItems[listItems.length - 1] += '\n' + line
        } else if (!line.trim() && listItems.length > 0) {
          // Blank line - if next line is a list item, break; otherwise skip it
          // Look ahead to see if next non-blank line is a list item
          let j = i + 1
          while (j < lines.length && !lines[j].trim()) {
            j++
          }
          if (
            j < lines.length &&
            lines[j].match(/^(\s*)([-*+]|\d+\.)\s+(.+)$/)
          ) {
            // Next line is a list item, so this blank line separates items - break
            break
          }
          // Otherwise, it's a blank line within the list item - skip it
        } else {
          break
        }
        i++
      }
      const content = listItems.join('\n')
      blocks.push({
        type: 'list',
        content,
        html: toHTML(content)
      })

      // If there's remaining content after the list, process it
      if (i < lines.length) {
        const remainingContent = lines.slice(i).join('\n').trim()
        if (remainingContent) {
          const remainingBlocks = parseMarkdownIntoBlocks(remainingContent)
          blocks.push(...remainingBlocks)
        }
      }
      continue
    }

    // Default to paragraph
    blocks.push({
      type: 'paragraph',
      content: trimmed,
      html: toHTML(trimmed)
    })
  }

  return blocks
}

/**
 * Transforms markdown content to HTML for insertion
 * For markdown, this returns only the first block's HTML
 * @param content - Markdown content
 * @returns HTML string converted from markdown (first block only)
 */
export function transformMarkdownContent(content: string): string {
  const blocks = parseMarkdownIntoBlocks(content)
  if (blocks.length === 0) return ''

  // Return only the first block's HTML
  return blocks[0].html
}

/**
 * Transforms HTML content for insertion (no transformation needed)
 * @param content - HTML content
 * @returns The HTML content as-is
 */
export function transformHtmlContent(content: string): string {
  return content
}

/**
 * Creates a new customBlock after the last block in the editor and returns temp ID
 * @param editor - The Tiptap editor instance
 * @param htmlContent - HTML content to insert into the new block
 * @param blockType - Type of block ('Heading', 'Paragraph', 'List')
 * @param level - Level for headings (1-6)
 * @returns The temporary ID of the created block
 */
function createNewBlock(
  editor: Editor,
  htmlContent: string,
  blockType: string = 'Paragraph',
  level?: number
): string {
  const { state, view } = editor

  // Find the last customBlock in the document
  let lastBlockPos = -1
  let lastBlockNode: Node | null = null

  state.doc.descendants((node, pos) => {
    if (node.type.name === 'customBlock') {
      lastBlockPos = pos
      lastBlockNode = node
    }
  })

  if (lastBlockPos === -1 || !lastBlockNode) return ''

  // Position after the last block
  const posAfter = lastBlockPos + (lastBlockNode as Node).nodeSize
  const tempId = `temp-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`

  // Create attributes for the new block
  const attrs: Record<string, any> = {
    id: tempId,
    type: blockType
  }

  if (blockType === 'Heading' && level) {
    attrs.level = level
  }

  // Create the new block node with an empty paragraph inside
  const newNode = state.schema.nodes.customBlock.create(attrs, [
    state.schema.nodes.paragraph.create()
  ])

  // Create transaction to insert the new block
  const tr = state.tr.insert(posAfter, newNode)

  // Set selection inside the new block
  const newPos = posAfter + 2 // After customBlock and paragraph
  tr.setSelection(TextSelection.create(tr.doc, newPos))

  // Apply the transaction
  view.dispatch(tr.scrollIntoView())

  // Insert content into the new block using editor chain
  // Use requestAnimationFrame to ensure transaction is applied
  requestAnimationFrame(() => {
    editor
      .chain()
      .focus()
      .setTextSelection({ from: newPos, to: newPos })
      .insertContent(htmlContent)
      .run()
  })

  return tempId
}

/**
 * Gets position information for the current block
 * @param editor - The Tiptap editor instance
 * @returns Object with prevPosition and nextPosition, or null if not found
 */
function getCurrentBlockPositionInfo(editor: Editor): {
  prevPosition: string | null
  nextPosition: string | null
} | null {
  const { state } = editor
  const { selection } = state
  const { $from } = selection

  // Find the current customBlock
  let currentBlockDepth = -1
  for (let d = $from.depth; d >= 0; d--) {
    if ($from.node(d).type.name === 'customBlock') {
      currentBlockDepth = d
      break
    }
  }

  if (currentBlockDepth === -1) return null

  const blockMapper = useBlockMapperStore()
  const $pos = state.doc.resolve($from.before(currentBlockDepth))
  const index = $pos.index()

  // Get position info from mapper
  const neighbors = blockMapper.getPrevNextPositionsForIndex(index)

  return {
    prevPosition: neighbors.prevPosition,
    nextPosition: neighbors.nextPosition
  }
}

/**
 * Inserts content into the editor at the current cursor position
 * For markdown type, inserts the first block and creates new blocks for subsequent content
 * @param editor - The Tiptap editor instance
 * @param content - The content to insert
 * @param type - The content type: 'text' (plain text), 'markdown', or 'html' (default: 'text')
 * @param documentId - Optional document ID for creating blocks on server (required for markdown multi-block)
 */
export function insertEditorContent(
  editor: Editor,
  content: string,
  type: ContentType = 'text',
  documentId?: number
): void {
  if (!editor || !content) return

  // Special handling for markdown to support multi-block insertion
  if (type === 'markdown') {
    const blocks = parseMarkdownIntoBlocks(content)

    if (blocks.length === 0) return

    // Insert first block into current position
    const firstBlock = blocks[0]
    editor.chain().focus().insertContent(firstBlock.html).run()

    // Create new blocks for remaining content
    if (blocks.length > 1) {
      const blockMapper = useBlockMapperStore()
      const positionInfo = getCurrentBlockPositionInfo(editor)

      // Prepare blocks for bulk creation with unique temp IDs
      const blocksToCreate = blocks.slice(1).map((block, index) => {
        let blockType = 'Paragraph'
        let level: number | undefined

        if (block.type === 'heading') {
          blockType = 'Heading'
          level = block.level
        } else if (block.type === 'list') {
          blockType = 'List'
        }

        // Extract text content from HTML for the API
        const textContent = getTextContent(block.html)
        const tempId = `temp-${Date.now()}-${index}-${Math.random()
          .toString(36)
          .substr(2, 9)}`

        return {
          tempId,
          data: {
            type: blockType,
            content: textContent,
            level,
            prevPosition: positionInfo?.prevPosition ?? null,
            nextPosition: positionInfo?.nextPosition ?? null
          },
          htmlContent: block.html,
          blockType,
          level
        }
      })

      // Wait for first block insertion to complete, then insert subsequent blocks
      requestAnimationFrame(() => {
        // Insert blocks sequentially
        const insertNextBlock = (
          index: number,
          lastInsertedTempId?: string
        ) => {
          console.log(
            `[insertEditorContent] Inserting block ${index + 1}/${
              blocksToCreate.length
            }`
          )

          if (index >= blocksToCreate.length) {
            // All blocks inserted, now call bulk create service
            console.log(
              '[insertEditorContent] All blocks inserted, calling bulk create'
            )
            if (documentId && blocksToCreate.length > 0) {
              BlockSyncService.bulkCreateBlocks(
                documentId,
                blocksToCreate
              ).catch((error) => {
                console.error('Error bulk creating blocks:', error)
              })
            }
            return
          }

          const blockInfo = blocksToCreate[index]

          // Get fresh state right before calculating position
          const { state, view } = editor

          // Try to find position after last inserted block first, otherwise use current cursor position
          let insertAfterPos: number | null = null
          if (lastInsertedTempId) {
            // Recalculate with fresh state
            let blockPos = -1
            let blockNode: Node | null = null

            state.doc.descendants((node, pos) => {
              if (
                node.type.name === 'customBlock' &&
                node.attrs.id === lastInsertedTempId
              ) {
                blockPos = pos
                blockNode = node
              }
            })

            if (blockPos !== -1 && blockNode) {
              insertAfterPos = blockPos + (blockNode as Node).nodeSize
              console.log(
                `[insertEditorContent] Found position after last block (${lastInsertedTempId}):`,
                insertAfterPos
              )
            }
          }

          if (insertAfterPos === null) {
            // Fall back to cursor position at root level (depth 1)
            const { selection } = state
            const { $from } = selection

            // Get position after the current block at root level (depth 1)
            // This is the same approach used in CustomExtensions.ts paste handler
            try {
              insertAfterPos = $from.after(1)
              console.log(
                `[insertEditorContent] Using cursor position (root level):`,
                insertAfterPos,
                `doc size: ${state.doc.content.size}`
              )
            } catch (error) {
              console.error(
                '[insertEditorContent] Error getting root position:',
                error
              )
              // Fallback: find last block and insert after it
              let lastBlockPos = -1
              let lastBlockNode: Node | null = null

              state.doc.descendants((node, pos) => {
                if (node.type.name === 'customBlock') {
                  lastBlockPos = pos
                  lastBlockNode = node
                }
              })

              if (lastBlockPos !== -1 && lastBlockNode) {
                insertAfterPos = lastBlockPos + (lastBlockNode as Node).nodeSize
                console.log(
                  `[insertEditorContent] Using last block position:`,
                  insertAfterPos
                )
              }
            }
          }

          // Validate position is within document bounds
          if (
            insertAfterPos === null ||
            insertAfterPos > state.doc.content.size
          ) {
            console.error(
              `[insertEditorContent] Failed to get valid insert position for block ${index}. Position: ${insertAfterPos}, doc size: ${state.doc.content.size}`
            )
            // Try to continue with next block
            setTimeout(
              () => insertNextBlock(index + 1, lastInsertedTempId),
              100
            )
            return
          }

          // Create attributes for the new block
          const attrs: Record<string, any> = {
            id: blockInfo.tempId,
            type: blockInfo.blockType
          }

          if (blockInfo.blockType === 'Heading' && blockInfo.level) {
            attrs.level = blockInfo.level
          }

          // Create the new block node with an empty paragraph inside
          const newNode = state.schema.nodes.customBlock.create(attrs, [
            state.schema.nodes.paragraph.create()
          ])

          // Create transaction to insert the new block
          const tr = state.tr.insert(insertAfterPos, newNode)

          // Set selection inside the new block
          const newPos = insertAfterPos + 2 // After customBlock and paragraph
          tr.setSelection(TextSelection.create(tr.doc, newPos))

          // Apply the transaction
          view.dispatch(tr.scrollIntoView())

          console.log(
            `[insertEditorContent] Block ${
              index + 1
            } inserted at position ${insertAfterPos}, tempId: ${
              blockInfo.tempId
            }`
          )

          // Insert content into the new block, then insert next block
          requestAnimationFrame(() => {
            editor
              .chain()
              .focus()
              .setTextSelection({ from: newPos, to: newPos })
              .insertContent(blockInfo.htmlContent)
              .run()

            // After content is inserted, find the block and prepare for next insertion
            setTimeout(() => {
              // Get fresh state after content insertion
              const { state: newState } = editor

              // Find the block we just inserted by tempId
              let blockPos = -1
              let blockNode: Node | null = null

              newState.doc.descendants((node, pos) => {
                if (
                  node.type.name === 'customBlock' &&
                  node.attrs.id === blockInfo.tempId
                ) {
                  blockPos = pos
                  blockNode = node
                }
              })

              if (blockPos !== -1 && blockNode) {
                // Move cursor to end of this block
                const endPos = blockPos + (blockNode as Node).nodeSize - 1
                if (endPos < newState.doc.content.size) {
                  editor
                    .chain()
                    .focus()
                    .setTextSelection({ from: endPos, to: endPos })
                    .run()
                }
              }

              // Insert next block after a short delay, passing the tempId of the block we just inserted
              setTimeout(
                () => insertNextBlock(index + 1, blockInfo.tempId),
                100
              )
            }, 150)
          })
        }

        // Start inserting blocks - first one goes after the current block
        // We need to wait a bit for the first block content to be inserted
        setTimeout(() => {
          insertNextBlock(0)
        }, 100)
      })
    }

    return
  }

  // Handle text and html types normally
  let transformedContent: string

  switch (type) {
    case 'html':
      transformedContent = transformHtmlContent(content)
      break
    case 'text':
    default:
      transformedContent = transformTextContent(content)
      break
  }

  editor.chain().focus().insertContent(transformedContent).run()
}

export function looksLikeHtml(str: string): boolean {
  return /<[^>]+>/.test(str)
}

export const decodeStringForNonHTML = (str: string): string => {
  const textarea = document.createElement('textarea')
  textarea.innerHTML = str
  return textarea.value
}

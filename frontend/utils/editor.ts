import type { Editor } from '@tiptap/vue-3'
import { toHTML } from './markdown'

/**
 * Content type for editor insertion
 */
export type ContentType = 'text' | 'markdown' | 'html'

/**
 * Transforms plain text content for insertion
 * @param content - Plain text content
 * @returns The content as-is (plain text)
 */
export function transformTextContent(content: string): string {
  return content
}

/**
 * Transforms markdown content to HTML for insertion
 * @param content - Markdown content
 * @returns HTML string converted from markdown
 */
export function transformMarkdownContent(content: string): string {
  return toHTML(content)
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
 * Inserts content into the editor at the current cursor position
 * @param editor - The Tiptap editor instance
 * @param content - The content to insert
 * @param type - The content type: 'text' (plain text), 'markdown', or 'html' (default: 'text')
 */
export function insertEditorContent(
  editor: Editor,
  content: string,
  type: ContentType = 'text'
): void {
  if (!editor || !content) return

  let transformedContent: string

  switch (type) {
    case 'markdown':
      transformedContent = transformMarkdownContent(content)
      break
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

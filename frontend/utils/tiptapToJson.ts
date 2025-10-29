import type { Editor } from '@tiptap/vue-3'
import type { ContentBlock } from '~/types/content'
import { customMarkdownSerializer } from '~/components/Library/TiptapExtensions/CustomMarkdownSerializer'
import { useBlockMapperStore } from '~/store/blockMapper'

/**
 * Converts Tiptap editor content back to ContentBlock array format
 * by traversing the ProseMirror document and extracting customBlockV2 nodes
 */
export function convertTiptapToJson(editor: Editor): ContentBlock[] {
  if (!editor) return []

  const blocks: ContentBlock[] = []
  const blockMapper = useBlockMapperStore()

  // Traverse the editor document to find all customBlockV2 nodes
  editor.state.doc.descendants((node, pos) => {
    if (node.type.name === 'customBlockV2') {
      // Extract block attributes
      const blockId = node.attrs.id
      const blockType = node.attrs.type || 'Paragraph'
      const level = node.attrs.level ? Number(node.attrs.level) : null
      const targetId = node.attrs.target_id
        ? Number(node.attrs.target_id)
        : null
      const position = node.attrs.position || ''

      // Serialize the block content to markdown
      const markdown = customMarkdownSerializer.serialize(node)

      // Get the resolved block ID (handles temp IDs)
      const resolvedId = blockMapper.resolveId(blockId) || blockId

      // Try to get existing block data to preserve metadata
      const existingBlock =
        typeof resolvedId === 'number'
          ? blockMapper.getBlockById(resolvedId)
          : null

      // Create ContentBlock object
      const contentBlock: ContentBlock = {
        id: typeof resolvedId === 'number' ? resolvedId : 0,
        position: position || existingBlock?.position || '',
        type: blockType,
        level: level || existingBlock?.level || null,
        content: markdown.trim(),
        target_type: existingBlock?.target_type || null,
        target_id: targetId || existingBlock?.target_id || null,
        created_at: existingBlock?.created_at || new Date().toISOString(),
        updated_at: new Date().toISOString()
      }

      blocks.push(contentBlock)
    }

    return true
  })

  return blocks
}

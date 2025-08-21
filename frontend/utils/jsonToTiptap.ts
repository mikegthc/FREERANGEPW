import { schema } from 'prosemirror-markdown'
import { defaultMarkdownParser } from 'prosemirror-markdown'
import { Node as ProseMirrorNode, type Attrs } from 'prosemirror-model'
import { customSchema } from '~/components/Library/TiptapExtensions/CustomSchema'
import type { ContentBlock } from '~/types/content'

// normalize prosemirror node + mark names to tiptap naming
function normalizeType(type: string): string {
  switch (type) {
    // block nodes
    case 'bullet_list':
      return 'bulletList'
    case 'ordered_list':
      return 'orderedList'
    case 'list_item':
      return 'listItem'
    case 'paragraph':
      return 'customParagraph'
    case 'heading':
      return 'heading'
    case 'text':
      return 'text'
    // marks
    case 'em':
      return 'italic'
    case 'strong':
      return 'bold'
    case 'link':
      return 'link'
    case 'underline':
      return 'underline'
    default:
      return type
  }
}

// deep-normalize a node tree (nodes + marks)
function normalizeNode(node: any): any {
  const normalized: any = {
    ...node,
    type: normalizeType(node.type)
  }

  if (node.attrs) {
    normalized.attrs = { ...node.attrs }
  }
  if (node.content) {
    normalized.content = node.content.map((child: any) => normalizeNode(child))
  }
  if (node.marks) {
    normalized.marks = node.marks.map((mark: any) => ({
      ...mark,
      type: normalizeType(mark.type)
    }))
  }
  return normalized
}

// Convert a single JSON block (Paragraph, Heading, List) into Tiptap node(s)
function convertBlock(block: ContentBlock) {
  const parsed = defaultMarkdownParser.parse(block.content || '')

  let nodes: ProseMirrorNode[] = []
  parsed.content.forEach((node) => {
    let attrs: Attrs = { ...(node.attrs || {}), id: block.id }

    if (block.type === 'Heading' && block.level) {
      attrs = { ...attrs, level: block.level }
    }

    nodes.push(
      ProseMirrorNode.fromJSON(customSchema, {
        ...node.toJSON(),
        attrs
      })
    )
  })

  return nodes
}

// Convert whole JSON array
export function convertJsonToTiptap(jsonArray: ContentBlock[]) {
  const docContent: any[] = []

  jsonArray.forEach((block) => {
    const nodes = convertBlock(block)
    nodes.forEach((n) => {
      const jsonNode = n.toJSON()
      docContent.push(normalizeNode(jsonNode))
    })
  })

  return {
    type: 'doc',
    content: docContent
  }
}

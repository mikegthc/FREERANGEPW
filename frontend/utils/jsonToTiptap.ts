import {
  schema as markdownSchema,
  defaultMarkdownParser
} from 'prosemirror-markdown'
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
      return 'paragraph'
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
  if (node.type === 'image') {
    return null // skip images
  }

  const normalized: any = {
    ...node,
    type: normalizeType(node.type)
  }

  if (node.attrs) {
    normalized.attrs = { ...node.attrs }
  }
  if (node.content) {
    normalized.content = node.content
      .map((child: any) => normalizeNode(child))
      .filter((child: any) => child !== null) // remove skipped images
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

  const childNodes: ProseMirrorNode[] = []
  parsed.content.forEach((node) => {
    if (node.type.name === 'image') {
      return // skip images
    }

    let attrs: Attrs = { ...(node.attrs || {}) }
    if (block.type === 'Heading' && block.level) {
      attrs = { ...attrs, level: block.level }
    }

    childNodes.push(
      ProseMirrorNode.fromJSON(customSchema, {
        ...node.toJSON(),
        attrs
      })
    )
  })

  const wrapperNode = customSchema.nodes.customBlock.create(
    {
      id: block.id,
      position: block.position,
      level: block.level,
      type: block.type,
      target_id: block.target_id
    },
    childNodes
  )

  return wrapperNode
}

// Convert whole JSON array
export function convertJsonToTiptap(jsonArray: ContentBlock[]) {
  const docContent: any[] = []

  jsonArray.forEach((block) => {
    // Convert each block to a single customBlock node
    if (['Heading', 'Paragraph', 'List'].includes(block.type)) {
      const wrappedNode = convertBlock(block)
      const jsonNode = wrappedNode.toJSON()

      // Normalize and push the single wrapped node
      docContent.push(normalizeNode(jsonNode))
    }
  })

  return {
    type: 'doc',
    content: docContent
  }
}

<template>
  <div>
    <template v-if="step === 'initial'">
      <div class="relative rounded-sm border color-bg shadow-md">
        <div class="w-60 flex flex-col p-1 items-start">
          <div class="text-zinc-500 text-xs p-2 hidden self-stretch">
            Use AI to do more
          </div>
          <nav class="flex flex-col text-sm self-stretch">
            <div class="text-zinc-500 text-xs p-2">Use AI to do more</div>
            <button
              class="flex p-1.5 items-center gap-2 self-stretch hover:color-bg-elevated"
              type="button"
              @click="selectItem('ask-ai')">
              <LucideSparkles
                :size="16"
                class="color-icon-magic" />
              Ask AI
            </button>
            <button
              class="flex p-1.5 items-center gap-2 self-stretch hover:color-bg-elevated"
              type="button"
              @click="fakeReplace">
              <LucideSparkles
                :size="16"
                class="color-icon-magic" />
              Fake Replace
            </button>
            <button
              class="flex p-1.5 items-center gap-2 self-stretch hover:color-bg-elevated"
              type="button"
              @click="generate({ operation: 'continue writing' })">
              <LucidePlay
                :size="16"
                class="color-icon-interactive" />
              Continue writing
            </button>
          </nav>
          <div class="text-zinc-500 text-xs p-2">Basic blocks</div>
          <nav class="flex flex-col text-sm self-stretch">
            <button
              class="flex p-1.5 items-center gap-2 self-stretch hover:color-bg-elevated"
              type="button"
              @click="toggleBlock('heading', 1)">
              <LucideHeading1
                :size="16"
                class="color-icon-muted" />
              Heading 1
            </button>
            <button
              class="flex p-1.5 items-center gap-2 self-stretch hover:color-bg-elevatedevated"
              type="button"
              @click="toggleBlock('heading', 2)">
              <LucideHeading2
                :size="16"
                class="color-icon-muted" />
              Heading 2
            </button>
            <button
              class="flex p-1.5 items-center gap-2 self-stretch hover:color-bg-elevated"
              type="button"
              @click="toggleBlock('heading', 3)">
              <LucideHeading3
                :size="16"
                class="color-icon-muted" />
              Heading 3
            </button>
            <button
              class="flex p-1.5 items-center gap-2 self-stretch hover:color-bg-elevated"
              type="button"
              @click="toggleBlock('bullet-list')">
              <LucideList
                :size="16"
                class="color-icon-muted" />
              Bullet List
            </button>
            <button
              class="flex p-1.5 items-center gap-2 self-stretch hover:color-bg-elevated"
              type="button"
              @click="toggleBlock('ordered-list')">
              <LucideListOrdered
                :size="16"
                class="color-icon-muted" />
              Numbered List
            </button>
          </nav>
        </div>
      </div>
    </template>
    <template v-else-if="step === 'ai-suggestions'">
      <LibraryTiptapExtensionsAICommandsMenu
        :editor="editor"
        @generate="generate" />
    </template>
    <template v-else-if="step === 'ai-result'">
      <LibraryTiptapExtensionsAIResultMenu
        type="generate"
        :result="generatedResult"
        :replace-input-enabled="replaceInputEnabled"
        :is-multi-rewrite="true"
        @accept="acceptText"
        @tryagain="generate(generatePayload)"
        @discard="discard"
        @customPrompt="generate({ operation: 'custom', prompt: $event })" />
    </template>
  </div>
</template>

<script lang="ts" setup>
import { marked } from 'marked'
import {
  LucideHeading1,
  LucideHeading2,
  LucideHeading3,
  LucideList,
  LucideListOrdered,
  LucidePencil,
  LucidePlay,
  LucideSparkles
} from 'lucide-vue-next'
import { DocumentService } from '~/services/documentService'
import { useContentStore } from '~/store/content'
import { useBlockMapperStore } from '~/store/blockMapper'
import { insertEditorContent, parseMarkdownIntoBlocks } from '~/utils/editor'
import type { Editor } from '@tiptap/vue-3'
import { TextSelection } from '@tiptap/pm/state'
import { customMarkdownSerializer } from '~/components/Library/TiptapExtensions/CustomMarkdownSerializer'

const contentStore = useContentStore()
const blockMapper = useBlockMapperStore()

const props = defineProps({
  editor: {
    type: Object,
    required: true
  }
})

const { editor } = props

const step = ref('initial')

const toggleBlock = (type: string, level: number | null = null) => {
  if (!deleteSlash()) return
  // Get the current suggestion range to delete the "/" trigger

  const chain = editor.chain().focus()
  switch (type) {
    case 'heading':
      if (level !== null) {
        chain.toggleHeading({ level }).run()
      }
      break
    case 'ordered-list':
      chain.toggleOrderedList().run()
      break
    case 'bullet-list':
      chain.toggleBulletList().run()
      break
    default:
      chain.run()
  }
}

const selectItem = (action: string) => {
  // Delete the "/" trigger first
  const { from, to } = editor.state.selection
  const rangeStart = Math.max(0, from - 1)
  const rangeEnd = to

  //editor.chain().focus().deleteRange({ from: rangeStart, to: rangeEnd }).run()

  // Handle AI actions
  if (action === 'ask-ai') {
    step.value = 'ai-suggestions'
  } else if (action === 'continue-writing') {
    step.value = 'ai-result'
  }
}

const getSelectionCustomBlockID = () => {
  const { $from, $to } = editor.state.selection

  const topLevelNode = $from.node(1)

  const id = topLevelNode?.attrs?.id

  if (typeof id === 'string' && id.startsWith('temp-')) {
    const resolved = blockMapper.resolveId(id)
    return resolved
  }

  return id
}

const generatedText = ref('')
const generatePayload = ref(null)
const responseID = ref<string | null>(null)
const generatedResult = ref('')
const replaceInputEnabled = ref(false)
const newCurrent = ref<string | null>(null)

const generate = async (operation: any) => {
  const blockID = getSelectionCustomBlockID()
  const documentID = contentStore.document?.id
  if (!documentID || !blockID) return

  generatePayload.value = {
    ...operation,
    response_id: responseID.value,
    current_content: '',
    selection: ''
  }

  replaceInputEnabled.value = false
  generatedResult.value = ''
  step.value = 'ai-result'

  DocumentService.generateContentDocumentContent(
    documentID,
    blockID,
    generatePayload.value,
    {
      onDelta: (chunk) => {
        generatedResult.value += chunk
      },
      onResponseID: (text: string) => (responseID.value = text),
      onFinal: (result: any) => {
        generatedResult.value = result.replacement
          ? Array.isArray(result.replacement)
            ? JSON.stringify(result)
            : result.replacement
          : JSON.stringify(result)
        newCurrent.value = result.new_current
        replaceInputEnabled.value = true
      },
      onDone: () => console.log('✅ stream finished')
    }
  )
}

const deleteSlash = (): boolean => {
  const { from, to } = editor.state.selection

  const rangeStart = Math.max(0, from - 1)
  const rangeEnd = to

  editor.chain().focus().deleteRange({ from: rangeStart, to: rangeEnd }).run()

  return true
}

// Types for replacement detection (same as BubbleMenu.vue)
type ReplacementKind = 'empty' | 'singleBlock' | 'multiBlock'

interface ReplacementBlockInfo {
  html: string
  markdown: string
  type: 'heading' | 'paragraph' | 'list'
  level?: number
}

interface ReplacementGroup {
  raw: string
  blocks: ReplacementBlockInfo[]
}

interface ReplacementDetectionResult {
  kind: ReplacementKind
  groups: ReplacementGroup[]
}

// Helper functions for content insertion
const normalizeReplacementText = (text: string): string => {
  return text.replace(/\\n/g, '\n')
}

const detectReplacement = (
  replacement: string | string[]
): ReplacementDetectionResult => {
  const groups: ReplacementGroup[] = []

  if (
    !replacement ||
    (Array.isArray(replacement) && replacement.length === 0)
  ) {
    return { kind: 'empty', groups }
  }

  // Handle JSON string responses (e.g., from multi-rewrite API)
  let processedReplacement: string | string[] = replacement

  if (typeof replacement === 'string' && replacement.trim().startsWith('{')) {
    try {
      const parsed = JSON.parse(replacement)
      // If it's a JSON object with a replacement field, extract it
      if (parsed && typeof parsed === 'object' && 'replacement' in parsed) {
        processedReplacement = parsed.replacement
      }
    } catch (e) {
      // Not valid JSON, treat as regular string
      processedReplacement = replacement
    }
  }

  // Normalize to array for processing
  const inputs = Array.isArray(processedReplacement)
    ? processedReplacement
    : [processedReplacement]

  for (const entry of inputs) {
    if (!entry) continue

    const normalized = normalizeReplacementText(entry)
    const parsedBlocks = parseMarkdownIntoBlocks(normalized)

    const blocks: ReplacementBlockInfo[] = parsedBlocks.map(
      (block: {
        html: string
        content: string
        type: 'heading' | 'paragraph' | 'list'
        level?: number
      }) => ({
        html: block.html,
        markdown: block.content,
        type: block.type,
        level: block.level
      })
    )

    groups.push({ raw: normalized, blocks })
  }

  const totalBlocks = groups.reduce(
    (sum, group) => sum + group.blocks.length,
    0
  )

  if (totalBlocks === 0) {
    return { kind: 'empty', groups }
  }

  const kind: ReplacementKind = totalBlocks === 1 ? 'singleBlock' : 'multiBlock'

  return { kind, groups }
}

const buildHtmlFromGroup = (group: ReplacementGroup): string => {
  if (!group.blocks.length) {
    return ''
  }

  return group.blocks
    .map((block) => block.html)
    .join('')
    .trim()
}

const groupContainsList = (group: ReplacementGroup): boolean => {
  // First check block types
  if (group.blocks.some((block) => block.type === 'list')) {
    return true
  }

  // Also check HTML structure as a fallback
  const html = buildHtmlFromGroup(group)
  if (!html) return false

  const trimmed = html.trim()
  if (!trimmed) return false

  const tempDiv = document.createElement('div')
  tempDiv.innerHTML = trimmed

  // Check if any child is a list element
  return Array.from(tempDiv.children).some(
    (child) => child.tagName === 'UL' || child.tagName === 'OL'
  )
}

const containsList = (html: string): boolean => {
  if (!html) return false
  const trimmed = html.trim()
  if (!trimmed) return false

  const tempDiv = document.createElement('div')
  tempDiv.innerHTML = trimmed

  // Check if any child is a list element
  return Array.from(tempDiv.children).some(
    (child) => child.tagName === 'UL' || child.tagName === 'OL'
  )
}

const extractListItems = (html: string): string => {
  if (!html) return ''

  const trimmed = html.trim()
  if (!trimmed) return ''

  const tempDiv = document.createElement('div')
  tempDiv.innerHTML = trimmed

  // Find all ul or ol elements and extract their li children
  const listItems: string[] = []
  const lists = tempDiv.querySelectorAll('ul, ol')

  lists.forEach((list) => {
    const items = list.querySelectorAll('li')
    items.forEach((li) => {
      listItems.push(li.outerHTML)
    })
  })

  // If we found list items, return them joined
  if (listItems.length > 0) {
    return listItems.join('')
  }

  // If no list items found, return original
  return trimmed
}

const isSelectionInList = (): boolean => {
  if (!editor) return false
  return editor.isActive('bulletList') || editor.isActive('orderedList')
}

const extractInlineContent = (html: string): string => {
  if (!html) return ''

  const trimmed = html.trim()
  if (!trimmed) return ''

  // If the content contains lists, preserve the full structure
  if (containsList(trimmed)) {
    return trimmed
  }

  // Create a temporary DOM element to parse HTML
  const tempDiv = document.createElement('div')
  tempDiv.innerHTML = trimmed

  let extractedContent = ''

  // If the content is wrapped in a single <p> tag, extract its inner content
  if (tempDiv.children.length === 1) {
    const child = tempDiv.children[0]
    // Check for paragraph, heading, or other block-level wrappers
    if (child.tagName === 'P' || child.tagName.match(/^H[1-6]$/)) {
      extractedContent = child.innerHTML
    } else {
      extractedContent = trimmed
    }
  } else if (tempDiv.children.length > 0) {
    // If there are multiple block-level children, extract innerHTML from each
    const blockTags = [
      'P',
      'H1',
      'H2',
      'H3',
      'H4',
      'H5',
      'H6',
      'DIV',
      'UL',
      'OL',
      'LI'
    ]
    const allBlockLevel = Array.from(tempDiv.children).every((child) =>
      blockTags.includes(child.tagName)
    )

    if (allBlockLevel) {
      // Extract innerHTML from all block-level children and join
      extractedContent = Array.from(tempDiv.children)
        .map((child) => child.innerHTML)
        .join('')
    } else {
      extractedContent = trimmed
    }
  } else {
    // No children, return the trimmed content
    extractedContent = trimmed
  }

  // Clean up: remove trailing whitespace, newlines, and empty tags
  return extractedContent.trim()
}

/**
 * Creates a new customBlock after the specified position at root level (depth 1)
 * Ensures the block is inserted as a sibling to other customBlocks, not inside one
 * Does NOT save to backend - that's handled by replaceMultiContentDocumentContent
 */
const createNewBlockAfter = (
  editor: Editor,
  afterPos: number,
  htmlContent: string,
  blockType: string = 'Paragraph',
  level?: number,
  tempId?: string
): number => {
  const { state, view } = editor
  const blockTempId =
    tempId || `temp-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`

  // Ensure we're inserting at root level (depth 1)
  // Resolve the position to check if it's inside a customBlock
  let rootInsertPos = afterPos

  try {
    const $pos = state.doc.resolve(afterPos)

    // Find the customBlock at depth 1 (root level) that contains or is before this position
    // We need to insert after the entire customBlock, not inside it
    for (let d = $pos.depth; d >= 1; d--) {
      const node = $pos.node(d)
      if (node.type.name === 'customBlock') {
        // Found a customBlock - insert after it
        const blockStart = $pos.start(d)
        rootInsertPos = blockStart + node.nodeSize
        break
      }
    }

    // If we didn't find a customBlock at depth 1, try using $from.after(1) to get root level position
    if (rootInsertPos === afterPos) {
      try {
        const { selection } = state
        const { $from } = selection
        // Get position after the current block at root level (depth 1)
        rootInsertPos = $from.after(1)
      } catch (e) {
        // Fallback: find the last customBlock
        let lastBlockPos = -1
        let lastBlockNode: any = null

        state.doc.descendants((node: any, pos: number) => {
          if (node.type.name === 'customBlock') {
            lastBlockPos = pos
            lastBlockNode = node
          }
        })

        if (lastBlockPos !== -1 && lastBlockNode) {
          rootInsertPos = lastBlockPos + lastBlockNode.nodeSize
        }
      }
    }
  } catch (e) {
    // If resolution fails, find the last block
    let lastBlockPos = -1
    let lastBlockNode: any = null

    state.doc.descendants((node: any, pos: number) => {
      if (node.type.name === 'customBlock') {
        lastBlockPos = pos
        lastBlockNode = node
      }
    })

    if (lastBlockPos !== -1 && lastBlockNode) {
      rootInsertPos = lastBlockPos + lastBlockNode.nodeSize
    }
  }

  // Validate the position is within document bounds
  if (rootInsertPos > state.doc.content.size) {
    rootInsertPos = state.doc.content.size
  }

  // Create attributes for the new block
  const attrs: Record<string, any> = {
    id: blockTempId,
    type: blockType
  }

  if (blockType === 'Heading' && level) {
    attrs.level = level
  }

  // Create the new block node with an empty paragraph inside
  const newNode = state.schema.nodes.customBlock.create(attrs, [
    state.schema.nodes.paragraph.create()
  ])

  // Create transaction to insert the new block at root level
  const tr = state.tr.insert(rootInsertPos, newNode)

  // Set selection inside the new block
  const newPos = rootInsertPos + 2 // After customBlock and paragraph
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

  return newPos
}

/**
 * Inserts multiple blocks of content at the current cursor position
 * For insertion (not replacement) - used in CommandsMenu
 */
const insertMulti = (replacementResult: ReplacementDetectionResult): void => {
  if (!editor) return

  const { groups } = replacementResult

  if (!groups.length) {
    return
  }

  const { state } = editor
  const { selection } = state
  const { from } = selection

  // Get current cursor position
  const insertPos = from

  // Check if we're in a list
  const isInList = isSelectionInList()

  if (replacementResult.kind === 'singleBlock') {
    // Single block insertion
    const group = groups[0]
    const rawHtml = buildHtmlFromGroup(group)
    const replacementIsList = groupContainsList(group)

    let htmlContent = ''

    if (isInList && replacementIsList) {
      // We're in a list and inserting list items - append to the list
      htmlContent = extractListItems(rawHtml).trim()
      editor.chain().focus().insertContent(htmlContent).run()
    } else if (replacementIsList) {
      // Inserting a list but not in a list - create new block
      htmlContent = rawHtml.trim()
      // Find the current customBlock to insert after
      const { $from } = state.selection
      let currentBlockPos = -1
      let currentBlockNode: any = null

      for (let d = $from.depth; d >= 0; d--) {
        const node = $from.node(d)
        if (node.type.name === 'customBlock') {
          currentBlockPos = $from.start(d)
          currentBlockNode = node
          break
        }
      }

      if (currentBlockPos !== -1 && currentBlockNode) {
        const afterPos = currentBlockPos + currentBlockNode.nodeSize
        createNewBlockAfter(editor as Editor, afterPos, htmlContent, 'List')
      } else {
        // Fallback: insert inline
        editor.chain().focus().insertContent(htmlContent).run()
      }
    } else {
      // Regular content - extract inline content to insert at cursor
      htmlContent = extractInlineContent(rawHtml)
      editor.chain().focus().insertContent(htmlContent).run()
    }
  } else {
    // Multiple blocks insertion
    // Strategy: Insert first block inline, then create new blocks for the rest

    // Separate list groups from non-list groups for special handling
    const listGroups: ReplacementGroup[] = []
    const nonListGroups: ReplacementGroup[] = []

    groups.forEach((group) => {
      if (groupContainsList(group)) {
        listGroups.push(group)
      } else {
        nonListGroups.push(group)
      }
    })

    // Process groups sequentially
    let firstBlockHandled = false

    const processGroup = (group: ReplacementGroup, index: number) => {
      const rawHtml = buildHtmlFromGroup(group)
      const replacementIsList = groupContainsList(group)

      if (!rawHtml.trim()) {
        return
      }

      if (!firstBlockHandled) {
        // First block: insert inline at cursor
        firstBlockHandled = true

        if (isInList && replacementIsList) {
          // In a list, inserting list items - append to list
          const listHtml = extractListItems(rawHtml).trim()
          editor.chain().focus().insertContent(listHtml).run()
        } else if (replacementIsList) {
          // Inserting a list but not in a list - insert inline (will create structure)
          editor.chain().focus().insertContent(rawHtml.trim()).run()
        } else {
          // Regular content - extract inline
          const htmlContent = extractInlineContent(rawHtml)
          editor.chain().focus().insertContent(htmlContent).run()
        }

        // After first block, process remaining blocks
        if (index < groups.length - 1) {
          requestAnimationFrame(() => {
            setTimeout(() => {
              // Find the customBlock that contains the current cursor position
              const { state } = editor
              const { selection } = state
              const { $from } = selection

              // Find the customBlock containing the cursor
              let cursorBlockPos = -1
              let cursorBlockNode: any = null

              for (let d = $from.depth; d >= 0; d--) {
                const node = $from.node(d)
                if (node.type.name === 'customBlock') {
                  cursorBlockPos = $from.start(d)
                  cursorBlockNode = node
                  break
                }
              }

              if (cursorBlockPos !== -1 && cursorBlockNode) {
                const insertAfterPos = cursorBlockPos + cursorBlockNode.nodeSize
                processRemainingBlocks(groups.slice(index + 1), insertAfterPos)
              } else {
                // Fallback: find last block
                let lastBlockPos = -1
                let lastBlockNode: any = null
                state.doc.descendants((node: any, pos: number) => {
                  if (node.type.name === 'customBlock') {
                    lastBlockPos = pos
                    lastBlockNode = node
                  }
                })
                if (lastBlockPos !== -1 && lastBlockNode) {
                  const insertAfterPos = lastBlockPos + lastBlockNode.nodeSize
                  processRemainingBlocks(
                    groups.slice(index + 1),
                    insertAfterPos
                  )
                }
              }
            }, 100)
          })
        }
      }
    }

    const processRemainingBlocks = async (
      remainingGroups: ReplacementGroup[],
      startInsertPos: number
    ) => {
      if (remainingGroups.length === 0) return

      let currentInsertPos = startInsertPos
      const currentBlockID = getSelectionCustomBlockID()
      const blocksToCreate: Array<{
        tempId: string
        htmlContent: string
        blockType: string
        level?: number
      }> = []

      // First, create all blocks in the editor (without saving)
      for (let index = 0; index < remainingGroups.length; index++) {
        const group = remainingGroups[index]
        const rawHtml = buildHtmlFromGroup(group)
        const replacementIsList = groupContainsList(group)

        if (!rawHtml.trim()) {
          continue
        }

        let htmlContent = ''
        let blockType = 'Paragraph'
        let level: number | undefined

        if (replacementIsList) {
          htmlContent = rawHtml.trim()
          blockType = 'List'
        } else {
          htmlContent = extractInlineContent(rawHtml)
          // Determine block type from first block in group
          if (group.blocks.length > 0) {
            const firstBlock = group.blocks[0]
            if (firstBlock.type === 'heading') {
              blockType = 'Heading'
              level = firstBlock.level
            }
          }
        }

        // Create block in editor
        const tempId = `temp-${Date.now()}-${index}-${Math.random()
          .toString(36)
          .substr(2, 9)}`
        const newPos = createNewBlockAfter(
          editor as Editor,
          currentInsertPos,
          htmlContent,
          blockType,
          level,
          tempId
        )

        // Store block info for bulk save
        blocksToCreate.push({
          tempId,
          htmlContent,
          blockType,
          level
        })

        // Update currentInsertPos for next block
        await new Promise<void>((resolve) => {
          requestAnimationFrame(() => {
            setTimeout(() => {
              const { state } = editor
              // Find the last block to get updated position
              let updatedLastBlockPos = -1
              let updatedLastBlockNode: any = null
              state.doc.descendants((node: any, pos: number) => {
                if (node.type.name === 'customBlock') {
                  updatedLastBlockPos = pos
                  updatedLastBlockNode = node
                }
              })
              if (updatedLastBlockPos !== -1 && updatedLastBlockNode) {
                currentInsertPos =
                  updatedLastBlockPos + updatedLastBlockNode.nodeSize
              }
              resolve()
            }, 100)
          })
        })
      }

      // Now save all blocks using replaceMultiContentDocumentContent
      if (blocksToCreate.length > 0) {
        await saveBlocksUsingReplaceMulti(blocksToCreate, currentBlockID)
      }
    }

    const saveBlocksUsingReplaceMulti = async (
      blocksToCreate: Array<{
        tempId: string
        htmlContent: string
        blockType: string
        level?: number
      }>,
      currentBlockId: string | number | null
    ) => {
      const documentID = contentStore.document?.id
      if (!documentID) {
        console.warn('[saveBlocksUsingReplaceMulti] No document ID')
        return
      }

      if (!currentBlockId) {
        console.warn('[saveBlocksUsingReplaceMulti] No current block ID found')
        return
      }

      console.log('currentBlockId:', currentBlockId)

      // Resolve the block ID using block mapper (handle temp IDs)
      const resolvedBlockId = blockMapper.resolveId(currentBlockId)
      console.log('resolvedBlockId:', resolvedBlockId)
      if (!resolvedBlockId || typeof resolvedBlockId !== 'number') {
        console.warn(
          '[saveBlocksUsingReplaceMulti] Could not resolve block ID:',
          currentBlockId
        )
        return
      }

      // Get block data from block mapper to get position
      const currentBlock = blockMapper.getBlockById(resolvedBlockId)
      if (!currentBlock) {
        console.warn(
          '[saveBlocksUsingReplaceMulti] Could not find block data for ID:',
          resolvedBlockId
        )
        return
      }

      console.log('[saveBlocksUsingReplaceMulti] Current block:', {
        id: resolvedBlockId,
        position: currentBlock.position,
        type: currentBlock.type
      })

      // Wait for all blocks to be inserted and content to be set
      await new Promise((resolve) => setTimeout(resolve, 300))

      // Get fresh state and serialize all blocks to markdown
      const { state: freshState } = editor
      const replacements: Array<{
        type: string
        content: string
        level?: number
      }> = []

      for (const blockInfo of blocksToCreate) {
        // Find the block by temp ID
        let blockNode: any = null
        freshState.doc.descendants((node: any) => {
          if (
            node.type.name === 'customBlock' &&
            node.attrs.id === blockInfo.tempId &&
            !blockNode
          ) {
            blockNode = node
          }
        })

        if (blockNode) {
          // Serialize block content to markdown
          const markdown = customMarkdownSerializer.serialize(blockNode)

          const replacement: any = {
            type: blockInfo.blockType,
            content: markdown
          }

          if (blockInfo.level !== undefined && blockInfo.level !== null) {
            replacement.level = blockInfo.level
          }

          replacements.push(replacement)
        }
      }

      if (replacements.length === 0) {
        console.warn('[saveBlocksUsingReplaceMulti] No replacements to save')
        return
      }

      try {
        // Call replaceMultiContentDocumentContent
        console.log('replacements:', replacements)
        const responses =
          await DocumentService.replaceMultiContentDocumentContent(documentID, {
            page_content_ids: [resolvedBlockId],
            replacements
          })

        console.log('responses:', responses)

        // Update block mapper and editor with real IDs
        blocksToCreate.forEach((blockInfo, index) => {
          if (responses[index]) {
            const response = responses[index]

            // Update block mapper
            blockMapper.setMapping(blockInfo.tempId, {
              id: response.id,
              position: response.position ?? null,
              type: response.type ?? null,
              level: response.level ?? null,
              target_id: response.target_id ?? null
            })

            // Add to data map
            blockMapper.setBlockData(response.id, {
              id: response.id,
              position: response.position,
              type: response.type,
              level: response.level,
              content: response.content,
              target_type: response.target_type,
              target_id: response.target_id,
              created_at: response.created_at,
              updated_at: response.updated_at
            })

            // Update the block node's ID attribute from temp ID to real ID
            const { state: updateState } = editor
            let blockPos = -1
            updateState.doc.descendants((node: any, pos: number) => {
              if (
                node.type.name === 'customBlock' &&
                node.attrs.id === blockInfo.tempId &&
                blockPos === -1
              ) {
                blockPos = pos
              }
            })

            if (blockPos !== -1) {
              const tr = updateState.tr
              const node = updateState.doc.nodeAt(blockPos)
              if (node) {
                tr.setNodeMarkup(blockPos, undefined, {
                  ...node.attrs,
                  id: response.id
                })
                editor.view.dispatch(tr)
              }
            }

            console.log(
              `[saveBlocksUsingReplaceMulti] Saved block ${blockInfo.tempId} -> ${response.id}`
            )
          }
        })
      } catch (error) {
        console.error('[saveBlocksUsingReplaceMulti] Error:', error)
      }
    }

    // Start processing from the first group
    groups.forEach((group, index) => {
      if (!firstBlockHandled) {
        processGroup(group, index)
      }
    })
  }
}

const acceptText = () => {
  if (!deleteSlash()) return

  // Parse the generated content
  const replacementResult = detectReplacement(generatedResult.value)

  if (replacementResult.kind === 'empty') {
    return
  }

  // Use insertMulti to handle insertion
  insertMulti(replacementResult)

  step.value = 'initial'
}

const discard = () => {
  step.value = 'initial'
}

const fakeReplace = () => {
  generatedResult.value = JSON.stringify({
    replacement: [
      '## Frequently Asked Questions',
      '### What coverage options does Allianz Car Insurance offer?',
      'Allianz provides a range of car insurance plans, including basic, smart, and premium options. Each plan is designed to meet different needs and preferences, allowing you to choose the coverage that best suits your situation. Whether you prefer managing your policy online or through a local agent, Allianz ensures a seamless experience.',
      '### How can I find an Allianz agent near me?',
      'With over 8,000 agents across Germany, finding a local Allianz agent is easy. You can visit our website and use the agent locator tool to find the nearest representative who can provide personalized assistance tailored to your needs.',
      '### Does Allianz Car Insurance support eco-friendly practices?',
      'Yes, Allianz partners with eco-friendly repair shops to offer environmentally conscious repair options. These initiatives help reduce the carbon footprint by minimizing the need for new parts and supporting sustainable practices.',
      '### Can I manage my Allianz Car Insurance policy online?',
      'Absolutely. Allianz offers a comprehensive online platform where you can manage your policy, make changes, and access support 24/7. This flexibility ensures that you can handle your insurance needs at your convenience.',
      '### What should I do in case of an accident?',
      'In the event of an accident, Allianz recommends contacting our customer service as soon as possible. Our team will guide you through the claims process and ensure you receive the necessary support and assistance.',
      '### How does Allianz Car Insurance cater to electric and hybrid vehicles?',
      'Allianz provides specialized coverage for electric and hybrid vehicles, including options for battery protection. Additionally, we offer services related to e-mobility, such as partnerships for wallbox installations and special charging rates.',
      '### Where can I learn more about Allianz Car Insurance products?',
      'For more detailed information about our car insurance products, visit [allianz.de/auto/kfz-versicherung](http://allianz.de/auto/kfz-versicherung). Our website provides in-depth details about each product line, helping you make an informed decision.'
    ],
    did_generate: true,
    new_selection_start: 0,
    new_selection_end: 2173,
    section_type: [
      'Heading',
      'Heading',
      'Paragraph',
      'Heading',
      'Paragraph',
      'Heading',
      'Paragraph',
      'Heading',
      'Paragraph',
      'Heading',
      'Paragraph',
      'Heading',
      'Paragraph',
      'Heading',
      'Paragraph'
    ],
    new_current: [
      '## Frequently Asked Questions',
      '### What coverage options does Allianz Car Insurance offer?',
      'Allianz provides a range of car insurance plans, including basic, smart, and premium options. Each plan is designed to meet different needs and preferences, allowing you to choose the coverage that best suits your situation. Whether you prefer managing your policy online or through a local agent, Allianz ensures a seamless experience.',
      '### How can I find an Allianz agent near me?',
      'With over 8,000 agents across Germany, finding a local Allianz agent is easy. You can visit our website and use the agent locator tool to find the nearest representative who can provide personalized assistance tailored to your needs.',
      '### Does Allianz Car Insurance support eco-friendly practices?',
      'Yes, Allianz partners with eco-friendly repair shops to offer environmentally conscious repair options. These initiatives help reduce the carbon footprint by minimizing the need for new parts and supporting sustainable practices.',
      '### Can I manage my Allianz Car Insurance policy online?',
      'Absolutely. Allianz offers a comprehensive online platform where you can manage your policy, make changes, and access support 24/7. This flexibility ensures that you can handle your insurance needs at your convenience.',
      '### What should I do in case of an accident?',
      'In the event of an accident, Allianz recommends contacting our customer service as soon as possible. Our team will guide you through the claims process and ensure you receive the necessary support and assistance.',
      '### How does Allianz Car Insurance cater to electric and hybrid vehicles?',
      'Allianz provides specialized coverage for electric and hybrid vehicles, including options for battery protection. Additionally, we offer services related to e-mobility, such as partnerships for wallbox installations and special charging rates.',
      '### Where can I learn more about Allianz Car Insurance products?',
      'For more detailed information about our car insurance products, visit [allianz.de/auto/kfz-versicherung](http://allianz.de/auto/kfz-versicherung). Our website provides in-depth details about each product line, helping you make an informed decision.'
    ]
  })
  acceptText()
}
</script>

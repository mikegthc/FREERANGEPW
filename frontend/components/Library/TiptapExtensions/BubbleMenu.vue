<template>
  <BubbleMenu
    v-if="editor"
    :editor="editor"
    :options="floatingOpts"
    :should-show="({ state }) => !state.selection.empty || activeMenu === 3">
    <!-- Panel 1 (top) -->
    <div
      v-if="activeMenu === 1"
      class="flex h-10 p-0.5 items-center rounded color-bg shadow-md bubble-menu">
      <button
        class="flex flex-1 p-2 min-w-24 h-9 justify-center items-center gap-2 rounded text-purple-600 hover:opacity-80"
        @click="handleAskAIClick">
        <LucideSparkles
          :size="16"
          :stroke-width="1" />
        Ask AI
      </button>

      <button
        class="hidden flex-1 p-2 min-w-24 h-9 justify-center items-center gap-2 rounded text-purple-600 hover:opacity-80"
        @click="fakePrompt">
        FakePrompt
      </button>

      <button
        class="hidden flex-1 p-2 min-w-24 h-9 justify-center items-center gap-2 rounded text-purple-600 hover:opacity-80"
        @click="fakeReplace">
        FakeReplace
      </button>

      <!-- P-h Selector -->

      <Popover v-model:open="phSelectOpen">
        <PopoverTrigger>
          <button
            class="flex flex-1 p-2 min-w-24 h-9 justify-center items-center gap-2 rounded hover:opacity-80">
            <template v-if="phSelectedItem">
              {{ phSelectedItem?.label }}
            </template>
            <template v-else>Text</template>
            <LucideChevronDown
              :size="16"
              :stroke-width="1" />
          </button>
        </PopoverTrigger>
        <PopoverContent class="p-0 w-auto">
          <Command>
            <CommandList>
              <CommandGroup>
                <CommandItem
                  v-for="item in phItems"
                  :key="item.value"
                  :value="item.value"
                  @select="applyPHSelect(item.value)"
                  class="gap-3">
                  <component
                    :is="item.icon"
                    :size="16"
                    :stroke-width="2"
                    class="text-blue-600" />
                  {{ item.label }}
                </CommandItem>
              </CommandGroup>
            </CommandList>
          </Command>
        </PopoverContent>
      </Popover>

      <!-- Toggles -->

      <Toggle
        v-model="isSelectionBold"
        @click="
          editor
            .chain()
            .focus()
            .deleteRange(editor.state.selection)
            .toggleBold()
            .run()
        ">
        <LucideBold
          :size="16"
          :stroke-width="2" />
      </Toggle>

      <Toggle
        v-model="isSelectionItalic"
        @click="editor.chain().focus().toggleItalic().run()">
        <LucideItalic
          :size="16"
          :stroke-width="2" />
      </Toggle>

      <Toggle
        v-model="isSelectionUnderline"
        @click="editor.chain().focus().toggleUnderline().run()">
        <LucideUnderline
          :size="16"
          :stroke-width="2" />
      </Toggle>

      <Toggle
        v-model="isSelectionList"
        @click="editor.chain().focus().toggleItalic().run()">
        <LucideList
          :size="16"
          :stroke-width="2" />
      </Toggle>

      <Toggle
        v-model="isSelectionOrderedList"
        @click="editor.chain().focus().toggleOrderedList().run()">
        <LucideListOrdered
          :size="16"
          :stroke-width="2" />
      </Toggle>

      <Toggle
        v-model="isSelectionOrderedList"
        @click="editor.chain().focus().toggleOrderedList().run()">
        <LucideListOrdered
          :size="16"
          :stroke-width="2" />
      </Toggle>

      <Toggle
        :pressed="isSelectionLink"
        @click="isSelectionLink ? unsetLink() : setLink()">
        <LucideLink
          :size="16"
          :stroke-width="2" />
      </Toggle>
    </div>

    <!-- Panel 2 (bottom) -->
    <div
      v-else-if="activeMenu === 2"
      class="bubble-menu">
      <LibraryTiptapExtensionsAIBubbleMenu
        ref="aiBubbleMenuRef"
        @rewrite="rewrite"
        :top-node="topLevelElement"
        @inputFocus="setSelectionState"
        @inputFocusOut="restoreEditorState"
        @close="handleClose" />
    </div>

    <div
      v-else-if="activeMenu === 3"
      class="bubble-menu">
      <LibraryTiptapExtensionsAIResultMenu
        type="rewrite"
        :result="rewriteResult"
        :is-multi-rewrite="isMultiRewrite"
        :replace-input-enabled="replaceInputEnabled"
        :error-message="errorMessage"
        @accept="replaceText"
        @tryagain="rewrite(rewritePayload)"
        @discard="discard"
        @customPrompt="rewrite({ operation: 'custom', prompt: $event })"
        @inputFocus="setSelectionState"
        @inputFocusOut="restoreEditorState" />
    </div>
  </BubbleMenu>

  <Dialog v-model:open="isConfirmCloseDialogOpen">
    <DialogContent class="max-w-sm">
      <div class="flex flex-col items-center">
        <LucideTriangleAlert
          :size="48"
          class="color-icon-warning" />
      </div>
      <div class="text-center">
        Do want to cancel the AI response or continue?
      </div>
      <div class="flex flex-col gap-2">
        <Button
          :variant="'outline'"
          @click="isConfirmCloseDialogOpen = false">
          Continue
        </Button>
        <Button
          :variant="'secondary'"
          @click="handleAIDiscard">
          Discard
        </Button>
      </div>
    </DialogContent>
  </Dialog>
</template>

<script lang="ts" setup>
import { ref, nextTick } from 'vue'
import {
  Editor,
  EditorContent,
  getHTMLFromFragment,
  posToDOMRect
} from '@tiptap/vue-3'
import { BubbleMenu } from '@tiptap/vue-3/menus'
import {
  LucideBold,
  LucideChevronDown,
  LucideHeading1,
  LucideHeading2,
  LucideHeading3,
  LucideHeading4,
  LucideItalic,
  LucideLink,
  LucideList,
  LucideListOrdered,
  LucideSparkles,
  LucideText,
  LucideTriangleAlert,
  LucideUnderline,
  type LucideIcon
} from 'lucide-vue-next'
import { DocumentService } from '~/services/documentService'
import { useContentStore } from '~/store/content'
import type { Selection } from '@tiptap/pm/state'
import { TextSelection } from '@tiptap/pm/state'
import { toMarkdown } from '~/utils/markdown'
import { parseMarkdownIntoBlocks } from '~/utils/editor'
import { useToast } from '~/components/ui/toast'
import { useBlockMapperStore } from '~/store/blockMapper'
import { customMarkdownSerializer } from '~/components/Library/TiptapExtensions/CustomMarkdownSerializer'

const contentStore = useContentStore()
const blockMapper = useBlockMapperStore()

interface PHItem {
  value: string
  label: string
  icon: LucideIcon
}

const { toast } = useToast()

const { editor } = defineProps<{ editor: Editor }>()

/* P-H Select */

const phItems: PHItem[] = [
  {
    value: 'p',
    label: 'Text',
    icon: LucideText
  },
  {
    value: 'h1',
    label: 'Heading 1',
    icon: LucideHeading1
  },
  {
    value: 'h2',
    label: 'Heading 2',
    icon: LucideHeading2
  },
  {
    value: 'h3',
    label: 'Heading 3',
    icon: LucideHeading3
  },
  {
    value: 'h4',
    label: 'Heading 4',
    icon: LucideHeading4
  }
]

const rewriteResult = ref('')
const lastSuccessResult = ref('')
const replaceInputEnabled = ref(true)
const errorMessage = ref('')
const phSelectOpen = ref(false)
const phSelectedItem = computed(() =>
  phItems.find((e) => e.value === phSelectCurrentType.value)
)

const phSelectCurrentType = ref('p')
const isSelectionBold = ref(false)
const isSelectionItalic = ref(false)
const isSelectionUnderline = ref(false)
const isSelectionList = ref(false)
const isSelectionOrderedList = ref(false)
const isSelectionLink = ref(false)

const topLevelElement = ref(null)
const aiBubbleMenuRef = ref<{ focusInput: () => void } | null>(null)

const applyPHSelect = (value: string) => {
  if (!editor) return
  phSelectCurrentType.value = value
  phSelectOpen.value = false
  if (value === 'p') {
    editor.chain().focus().setParagraph().run()
  } else {
    const level = parseInt(value.replace('h', ''))
    editor.chain().focus().toggleHeading({ level }).run()
  }
}

watch(
  () => editor?.state.selection,
  () => {
    if (!editor) return
    const { $from, $to } = editor.state.selection

    const topLevelNode = $from.node(1)

    topLevelElement.value = topLevelNode

    if ($from.sameParent($to)) {
      const node = $from.node($from.depth)
      phSelectCurrentType.value =
        node.type.name === 'heading' ? `h${node.attrs.level}` : 'p'
    }

    isSelectionBold.value = editor.isActive('bold')
    isSelectionItalic.value = editor.isActive('italic')
    isSelectionUnderline.value = editor.isActive('underline')

    isSelectionList.value = editor.isActive('bulletList')
    isSelectionOrderedList.value = editor.isActive('orderedList')
    isSelectionLink.value = editor.isActive('link')
  }
)

const setLink = () => {
  const url = prompt('Enter URL')
  if (url) {
    editor.chain().focus().extendMarkRange('link').setLink({ href: url }).run()
  }
}

const unsetLink = () => {
  editor.chain().focus().extendMarkRange('link').unsetLink().run()
}

const fakeReplace = () => {
  rewriteResult.value = JSON.stringify({
    replacement: [
      'If your buy-to-let property becomes uninhabitable due to an insured event, you can receive up to 15% of the combined Building and Contents Sum Insured for loss of rent. This support can help manage expenses during tough times. Whether you own a single property or manage a large portfolio, Allianz is dedicated to providing tailored solutions to meet your needs. With extensive experience in insuring buy-to-let and investment properties, our policies are crafted to protect your investments effectively.',
      'From single-property landlords to those managing large portfolios, Allianz is here to support your requirements.',
      'With years of experience in insuring buy-to-let and investment properties, our policies are designed to protect your investments effectively.'
    ],
    did_change: true,
    new_selection_start: 0,
    new_selection_end: 805,
    section_type: ['Paragraph', 'Paragraph', 'Paragraph'],
    new_current: [
      'If your buy-to-let property becomes uninhabitable due to an insured event, you can receive up to 15% of the combined Building and Contents Sum Insured for loss of rent. This support can help manage expenses during tough times. Whether you own a single property or manage a large portfolio, Allianz is dedicated to providing tailored solutions to meet your needs. With extensive experience in insuring buy-to-let and investment properties, our policies are crafted to protect your investments effectively.',
      'From single-property landlords to those managing large portfolios, Allianz is here to support your requirements.',
      'With years of experience in insuring buy-to-let and investment properties, our policies are designed to protect your investments effectively.'
    ]
  })
  replaceText()
}

const fakePrompt = () => {
  rewriteResult.value = JSON.stringify({
    replacement: [
      'If your buy-to-let property becomes uninhabitable due to an insured event, you can receive up to 15% of the combined Building and Contents Sum Insured for loss of rent. This support can help manage expenses during tough times. Whether you own a single property or manage a large portfolio, Allianz is dedicated to providing tailored solutions to meet your needs. With extensive experience in insuring buy-to-let and investment properties, our policies are crafted to protect your investments effectively.',
      'From single-property landlords to those managing large portfolios, Allianz is here to support your requirements.',
      'With years of experience in insuring buy-to-let and investment properties, our policies are designed to protect your investments effectively.'
    ],
    did_change: true,
    new_selection_start: 0,
    new_selection_end: 805,
    section_type: ['Paragraph', 'Paragraph', 'Paragraph'],
    new_current: [
      'If your buy-to-let property becomes uninhabitable due to an insured event, you can receive up to 15% of the combined Building and Contents Sum Insured for loss of rent. This support can help manage expenses during tough times. Whether you own a single property or manage a large portfolio, Allianz is dedicated to providing tailored solutions to meet your needs. With extensive experience in insuring buy-to-let and investment properties, our policies are crafted to protect your investments effectively.',
      'From single-property landlords to those managing large portfolios, Allianz is here to support your requirements.',
      'With years of experience in insuring buy-to-let and investment properties, our policies are designed to protect your investments effectively.'
    ]
  })
  isMultiRewrite.value = true
  activeMenu.value = 3
}

/*ASK AI*/
const activeMenu = ref(1)
const editorWidth = ref(0)
const editorLeft = ref(0)

const calcEditorRect = () => {
  const dom = editor.view.dom as HTMLElement
  const { width, left } = dom.getBoundingClientRect()
  editorWidth.value = width
  editorLeft.value = left
}

// floating options
const floatingOpts = computed(() => ({
  placement: 'bottom-start',
  middleware: [
    // ensure no flipping unless explicitly needed
    { name: 'flip', options: { fallbackPlacements: [] } },
    { name: 'offset', options: { mainAxis: 10 } }
  ],
  getReferenceClientRect:
    activeMenu.value === 2
      ? () => {
          const sel = window.getSelection()
          if (sel?.rangeCount) {
            const rect = sel.getRangeAt(0).getBoundingClientRect()
            return {
              top: rect.bottom,
              bottom: rect.bottom,
              left: rect.left,
              right: rect.right,
              width: rect.width,
              height: rect.height
            }
          }
          calcEditorRect()
          return {
            top: 0,
            bottom: 0,
            left: editorLeft.value,
            right: editorLeft.value + editorWidth.value,
            width: editorWidth.value,
            height: 0
          }
        }
      : undefined
}))

watch(activeMenu, async () => {
  // ensure editorWidth & editorLeft are accurate
  await nextTick()
  calcEditorRect()
  // force Floating UI to recalc position
  const plugin = editor.view.pluginViews.find((p: any) => p.update && p.element)
  plugin?.update(editor.view, null)

  const selectedBlocksData = getCurrentSelectedBlockData()
  console.log('selectedBlocksData:', selectedBlocksData)
})

editor.on('selectionUpdate', ({ editor }) => {
  if (editor.state.selection.empty) {
    // Remove highlight when selection becomes empty (menu closes)
    if (aiSelectionState.value) {
      removeAISelectionHighlight()
    }
    activeMenu.value = 1
  }
})

const getSelectionCustomBlockID = () => {
  const { $from, $to } = editor.state.selection

  const topLevelNode = $from.node(1)

  return topLevelNode.attrs.id
}

const getSelectedText = () => {
  const { state } = editor

  const selectedText = editor.state.doc.textBetween(
    editor.state.selection.from,
    editor.state.selection.to,
    '\n'
  )

  return selectedText
}

const deprecatedGetCurrentCustomBlockMarkdown = (): string => {
  const { $from } = editor.state.selection
  for (let depth = $from.depth; depth >= 0; depth--) {
    const nodeAtDepth = $from.node(depth)
    if (nodeAtDepth.type.name === 'customBlock') {
      const html = getHTMLFromFragment(nodeAtDepth.content, editor.schema)
      return toMarkdown(html)
    }
  }
  return ''
}

const resolveBlockId = (blockId: any): number | null => {
  if (blockId === null || blockId === undefined) return null

  // Handle temp IDs (strings starting with 'temp-')
  if (typeof blockId === 'string' && blockId.startsWith('temp-')) {
    const resolved = blockMapper.resolveId(blockId)
    return resolved !== null && typeof resolved === 'number' ? resolved : null
  }

  // Handle string numbers (e.g., '1127')
  if (typeof blockId === 'string' && /^\d+$/.test(blockId)) {
    return parseInt(blockId, 10)
  }

  // Handle actual numbers
  if (typeof blockId === 'number') {
    return blockId
  }

  return null
}

const getSelectedBlocksData = (): Array<{
  id: number
  selection: string
  current_content: string
}> | null => {
  if (!editor) {
    console.log('[getSelectedBlocksData] No editor')
    return null
  }

  const { state } = editor
  const { selection } = state
  const { from, to } = selection

  console.log('[getSelectedBlocksData] Selection:', {
    from,
    to,
    empty: selection.empty
  })

  if (selection.empty) {
    console.log('[getSelectedBlocksData] Selection is empty')
    return null
  }

  const blocks: Map<
    number,
    { id: number; selection: string; current_content: string }
  > = new Map()

  let nodesFound = 0
  let customBlocksFound = 0

  // Traverse all nodes in the selection
  state.doc.nodesBetween(from, to, (node, pos) => {
    nodesFound++
    console.log(`[getSelectedBlocksData] Node found at pos ${pos}:`, {
      type: node.type.name,
      attrs: node.attrs,
      nodeSize: node.nodeSize
    })

    if (node.type.name === 'customBlock') {
      customBlocksFound++
      console.log(`[getSelectedBlocksData] CustomBlock found at pos ${pos}:`, {
        id: node.attrs.id,
        type: node.attrs.type
      })

      const blockId = resolveBlockId(node.attrs.id)
      console.log(`[getSelectedBlocksData] Resolved block ID:`, {
        original: node.attrs.id,
        resolved: blockId
      })

      if (blockId === null) {
        console.log('[getSelectedBlocksData] Block ID is null, skipping')
        return
      }

      // Get the full content of this block
      const blockHTML = getHTMLFromFragment(node.content, editor.schema)
      const blockMarkdown = toMarkdown(blockHTML)

      // Calculate the selection within this block
      const blockStart = pos + 1 // +1 to skip the customBlock node itself
      const blockEnd = pos + node.nodeSize - 1

      console.log(`[getSelectedBlocksData] Block bounds:`, {
        blockStart,
        blockEnd,
        selectionFrom: from,
        selectionTo: to
      })

      // Determine what part of the selection overlaps with this block
      const selectionStart = Math.max(from, blockStart)
      const selectionEnd = Math.min(to, blockEnd)

      if (selectionStart < selectionEnd) {
        // Get the selected content within this block
        const selectedFragment = state.doc.slice(selectionStart, selectionEnd)
        const selectedHTML = getHTMLFromFragment(
          selectedFragment.content,
          editor.schema
        )
        const selectedMarkdown = toMarkdown(selectedHTML)

        console.log(
          `[getSelectedBlocksData] Adding block ${blockId} with selection:`,
          {
            selectionMarkdown: selectedMarkdown.substring(0, 50) + '...',
            blockMarkdown: blockMarkdown.substring(0, 50) + '...'
          }
        )

        // If this block is already in the map, use the full block content as selection
        if (blocks.has(blockId)) {
          blocks.set(blockId, {
            id: blockId,
            selection: blockMarkdown, // Use full block if multiple selections
            current_content: blockMarkdown
          })
        } else {
          blocks.set(blockId, {
            id: blockId,
            selection: selectedMarkdown || blockMarkdown,
            current_content: blockMarkdown
          })
        }
      } else if (!blocks.has(blockId)) {
        console.log(
          `[getSelectedBlocksData] Adding block ${blockId} (full block)`
        )
        // Block is partially selected or fully selected, include it
        blocks.set(blockId, {
          id: blockId,
          selection: blockMarkdown,
          current_content: blockMarkdown
        })
      }
    }
  })

  console.log(`[getSelectedBlocksData] Summary:`, {
    totalNodesFound: nodesFound,
    customBlocksFound,
    blocksInMap: blocks.size
  })

  const result = Array.from(blocks.values())
  console.log('[getSelectedBlocksData] Result:', result)
  return result.length > 0 ? result : null
}

type SelectionKind = 'empty' | 'singleBlock' | 'multiBlock'

interface SelectionBlockInfo {
  blockId: string | number | null
  pos: number
  from: number
  to: number
  selectionFrom: number
  selectionTo: number
  selection: string
  current_content: string
}

interface SelectionDetectionResult {
  kind: SelectionKind
  blocks: SelectionBlockInfo[]
}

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

const normalizeReplacementText = (text: string): string => {
  return text.replace(/\\n/g, '\n')
}

const getCurrentSelectedBlockData = (): SelectionDetectionResult => {
  if (!editor) {
    return { kind: 'empty', blocks: [] }
  }

  const { state } = editor
  const { selection } = state

  if (selection.empty) {
    return { kind: 'empty', blocks: [] }
  }

  const { from, to } = selection
  const blocks: SelectionBlockInfo[] = []
  const seenBlockIds = new Set<string | number | null>()

  // First, find all customBlocks that intersect with the selection
  state.doc.nodesBetween(from, to, (node, pos) => {
    if (node.type.name !== 'customBlock') {
      return true
    }

    const blockId = resolveBlockId(node.attrs.id) ?? null

    // Skip if we've already processed this block
    if (seenBlockIds.has(blockId)) {
      return false
    }
    seenBlockIds.add(blockId)

    // Calculate block boundaries (content area, excluding the block wrapper)
    const blockStart = pos + 1
    const blockEnd = pos + node.nodeSize - 1

    // Calculate the actual selection range within this block
    const selectionFrom = Math.max(from, blockStart)
    const selectionTo = Math.min(to, blockEnd)

    // Only include blocks where there's actual content selected
    // Check if selection has meaningful range inside the block
    if (selectionFrom >= selectionTo) {
      return false
    }

    // Calculate the selection range size within this block
    const selectionSize = selectionTo - selectionFrom

    // Ensure there's actual text content selected within the block
    // Get the text content in the selection range within this block
    const selectedText = state.doc.textBetween(
      selectionFrom,
      selectionTo,
      ' ',
      ' '
    )
    const hasContent = selectedText.trim().length > 0

    // Only include blocks where:
    // 1. There's actual text content selected, AND
    // 2. The selection range is meaningful (not just a single character at boundary)
    // This prevents including blocks that are just touched by the selection
    // but don't actually have selected content
    if (!hasContent || selectionSize < 2) {
      return false
    }

    // Get the full content of this block (same logic as getSelectedBlocksData)
    const blockHTML = getHTMLFromFragment(node.content, editor.schema)
    const blockMarkdown = toMarkdown(blockHTML)

    // Get the selected content within this block
    const selectedFragment = state.doc.slice(selectionFrom, selectionTo)
    const selectedHTML = getHTMLFromFragment(
      selectedFragment.content,
      editor.schema
    )
    const selectedMarkdown = toMarkdown(selectedHTML)

    // Use selected markdown if available, otherwise use full block markdown
    const selectionMarkdown = selectedMarkdown || blockMarkdown

    blocks.push({
      blockId,
      pos,
      from: blockStart,
      to: blockEnd,
      selectionFrom,
      selectionTo,
      selection: selectionMarkdown,
      current_content: blockMarkdown
    })

    return false
  })

  if (blocks.length === 0) {
    return { kind: 'empty', blocks }
  }

  const kind: SelectionKind = blocks.length === 1 ? 'singleBlock' : 'multiBlock'

  return { kind, blocks }
}

/* Replacement Detection */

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

/**
 * Checks if a replacement group contains list elements that should be preserved
 */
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

/**
 * Checks if HTML contains list elements (ul, ol) that should be preserved
 */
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

/**
 * Extracts list items (li elements) from HTML, removing the ul/ol wrapper
 * This is used when replacing content within a list to avoid creating nested lists
 */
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

/**
 * Checks if the current selection is inside a list (bulletList or orderedList)
 */
const isSelectionInList = (): boolean => {
  if (!editor) return false
  return editor.isActive('bulletList') || editor.isActive('orderedList')
}

/**
 * Finds list item boundaries for the given selection range
 * Returns the adjusted from/to positions that include complete list items
 * Only includes list items that actually intersect with the selection
 */
const findListItemBoundaries = (
  from: number,
  to: number
): { from: number; to: number } | null => {
  if (!editor) return null

  const { state } = editor
  const { doc } = state

  const listItemPositions: Array<{ start: number; end: number }> = []

  // Find all list items that actually intersect with the selection range
  // We need to be precise - only include items where the selection actually overlaps
  doc.nodesBetween(from, to, (node, pos) => {
    if (node.type.name === 'listItem') {
      const itemStart = pos
      const itemEnd = pos + node.nodeSize

      // Calculate the actual overlap between selection and list item
      const overlapStart = Math.max(from, itemStart)
      const overlapEnd = Math.min(to, itemEnd)

      // Only include if there's meaningful overlap (at least 1 character)
      // and the list item has content
      if (overlapEnd > overlapStart) {
        const itemText = node.textContent.trim()
        // Only include non-empty list items
        if (itemText.length > 0) {
          listItemPositions.push({ start: itemStart, end: itemEnd })
        }
      }
      // Don't descend into list items
      return false
    }
    return true
  })

  if (listItemPositions.length === 0) {
    return null
  }

  // Return the boundaries of all intersecting list items
  const listItemStart = Math.min(...listItemPositions.map((p) => p.start))
  const listItemEnd = Math.max(...listItemPositions.map((p) => p.end))

  return { from: listItemStart, to: listItemEnd }
}

/**
 * Extracts inline content from HTML, removing block-level wrappers like <p> tags
 * This is used for single block replacements to avoid creating new lines
 * Lists (ul, ol) are preserved as-is to maintain their structure
 */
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
  // Replace multiple spaces with single space, but preserve HTML structure
  return extractedContent.trim()
}

const insertSingle = (
  selectionResult: SelectionDetectionResult,
  replacementResult: ReplacementDetectionResult
): void => {
  if (!editor) return

  const targetBlock = selectionResult.blocks[0]
  const replacementGroup = replacementResult.groups[0]

  if (!targetBlock || !replacementGroup) {
    return
  }

  const rawHtml = buildHtmlFromGroup(replacementGroup)
  let htmlContent = ''

  // Check if we're replacing within a list
  const isInList = isSelectionInList()
  const replacementIsList = groupContainsList(replacementGroup)

  if (isInList && replacementIsList) {
    // Both selection and replacement are lists - extract just the list items
    // to avoid creating nested ul/ol structures
    htmlContent = extractListItems(rawHtml).trim()

    // Find list item boundaries to replace entire list items, not partial content
    // This prevents leaving empty list items behind
    const boundaries = findListItemBoundaries(
      Math.min(targetBlock.selectionFrom, targetBlock.selectionTo),
      Math.max(targetBlock.selectionFrom, targetBlock.selectionTo)
    )

    if (boundaries) {
      const from = boundaries.from
      const to = boundaries.to

      // Replace the list items
      editor.chain().focus().insertContentAt({ from, to }, htmlContent).run()

      // Clean up any empty list items that might have been created
      requestAnimationFrame(() => {
        if (!editor) return
        const { state } = editor
        const { doc } = state

        // Find empty list items near the replacement area
        const emptyItems: Array<{ pos: number; size: number }> = []

        doc.nodesBetween(
          Math.max(0, from - 10),
          Math.min(doc.content.size, to + 10),
          (node, pos) => {
            if (node.type.name === 'listItem') {
              const itemText = node.textContent.trim()
              if (itemText.length === 0) {
                // Collect empty list items to delete
                emptyItems.push({ pos, size: node.nodeSize })
                return false // Don't descend
              }
            }
            return true
          }
        )

        // Delete empty list items in reverse order to maintain positions
        if (emptyItems.length > 0) {
          const tr = state.tr
          emptyItems
            .sort((a, b) => b.pos - a.pos)
            .forEach(({ pos, size }) => {
              tr.delete(pos, pos + size)
            })
          editor.view.dispatch(tr)
        }
      })

      return
    }
  } else if (replacementIsList) {
    // Replacement is a list but selection is not - preserve full structure
    htmlContent = rawHtml.trim()
  } else {
    // Regular content - extract inline content to avoid creating new lines
    htmlContent = extractInlineContent(rawHtml)
  }

  if (!htmlContent) {
    return
  }

  const from = Math.min(targetBlock.selectionFrom, targetBlock.selectionTo)
  const to = Math.max(targetBlock.selectionFrom, targetBlock.selectionTo)

  editor.chain().focus().insertContentAt({ from, to }, htmlContent).run()
}

const insertMulti = (
  selectionResult: SelectionDetectionResult,
  replacementResult: ReplacementDetectionResult
): void => {
  if (!editor) return

  const { blocks } = selectionResult
  const { groups } = replacementResult

  if (!blocks.length || !groups.length) {
    return
  }

  if (selectionResult.kind === 'singleBlock' && groups.length > 1) {
    // Multiple blocks replacing content in a single block
    const isInList = isSelectionInList()

    const htmlContent = groups
      .map((group) => {
        const rawHtml = buildHtmlFromGroup(group)
        const replacementIsList = groupContainsList(group)

        if (isInList && replacementIsList) {
          // Extract list items to avoid nested lists
          return extractListItems(rawHtml).trim()
        } else if (replacementIsList) {
          // Preserve full list structure
          return rawHtml.trim()
        } else {
          // Extract inline content
          return extractInlineContent(rawHtml).trim()
        }
      })
      .filter(Boolean)
      .join('')
      .trim()

    if (!htmlContent) {
      return
    }

    const targetBlock = blocks[0]
    let from = Math.min(targetBlock.selectionFrom, targetBlock.selectionTo)
    let to = Math.max(targetBlock.selectionFrom, targetBlock.selectionTo)

    // If replacing list items, find boundaries to replace entire items
    if (isInList && groups.some((group) => groupContainsList(group))) {
      const boundaries = findListItemBoundaries(from, to)
      if (boundaries) {
        from = boundaries.from
        to = boundaries.to
      }
    }

    editor.chain().focus().insertContentAt({ from, to }, htmlContent).run()

    return
  }

  const pairCount = Math.min(blocks.length, groups.length)

  const pairs = Array.from({ length: pairCount }, (_, index) => ({
    block: blocks[index],
    group: groups[index]
  }))

  // Process pairs in reverse order to maintain correct positions
  // Use async iteration to ensure each replacement completes before the next
  const processReplacements = async () => {
    const sortedPairs = pairs.sort(
      (a, b) => b.block.selectionFrom - a.block.selectionFrom
    )

    for (const { block, group } of sortedPairs) {
      const rawHtml = buildHtmlFromGroup(group)
      const replacementIsList = groupContainsList(group)

      // Check if this specific block selection is in a list
      // Check at the block's position, not the global selection
      let isInList = false
      try {
        const { state } = editor
        const blockFrom = Math.min(block.selectionFrom, block.selectionTo)
        const $pos = state.doc.resolve(blockFrom)

        // Check if we're inside a bulletList or orderedList at this position
        for (let depth = $pos.depth; depth > 0; depth--) {
          const node = $pos.node(depth)
          if (
            node.type.name === 'bulletList' ||
            node.type.name === 'orderedList'
          ) {
            isInList = true
            break
          }
        }
      } catch (e) {
        // Fallback to global check
        isInList = isSelectionInList()
      }

      let htmlContent = ''
      let from = Math.min(block.selectionFrom, block.selectionTo)
      let to = Math.max(block.selectionFrom, block.selectionTo)

      if (isInList && replacementIsList) {
        // Extract list items to avoid nested lists
        htmlContent = extractListItems(rawHtml).trim()

        // Find list item boundaries to replace entire list items
        const boundaries = findListItemBoundaries(from, to)
        if (boundaries) {
          from = boundaries.from
          to = boundaries.to

          // Replace the list items
          editor
            .chain()
            .focus()
            .insertContentAt({ from, to }, htmlContent)
            .run()

          // Wait for the replacement to complete, then clean up empty items
          await new Promise((resolve) => {
            requestAnimationFrame(() => {
              if (!editor) {
                resolve(undefined)
                return
              }
              const { state } = editor
              const { doc } = state

              // Find empty list items near the replacement area
              const emptyItems: Array<{ pos: number; size: number }> = []

              // Search a wider area to catch any empty list items
              const searchStart = Math.max(0, from - 50)
              const searchEnd = Math.min(doc.content.size, to + 50)

              doc.nodesBetween(searchStart, searchEnd, (node, pos) => {
                if (node.type.name === 'listItem') {
                  const itemText = node.textContent.trim()
                  // Check if list item is empty or only contains whitespace/zero-width spaces
                  if (itemText.length === 0 || /^[\u200B\s]*$/.test(itemText)) {
                    emptyItems.push({ pos, size: node.nodeSize })
                    return false
                  }
                }
                return true
              })

              // Delete empty list items in reverse order
              if (emptyItems.length > 0) {
                const tr = state.tr
                emptyItems
                  .sort((a, b) => b.pos - a.pos)
                  .forEach(({ pos, size }) => {
                    tr.delete(pos, pos + size)
                  })
                editor.view.dispatch(tr)
              }
              resolve(undefined)
            })
          })

          continue
        }
      } else if (isInList && !replacementIsList) {
        // Selection is in a list but replacement is not (e.g., list -> paragraph)
        // Need to exit the list structure and replace with paragraph content
        htmlContent = extractInlineContent(rawHtml).trim()

        // Find list item boundaries to replace entire list items
        const boundaries = findListItemBoundaries(from, to)
        if (boundaries) {
          from = boundaries.from
          to = boundaries.to
        }
      } else if (replacementIsList) {
        // Replacement is a list but selection is not - preserve full structure
        htmlContent = rawHtml.trim()
      } else {
        // Extract inline content
        htmlContent = extractInlineContent(rawHtml).trim()
      }

      if (!htmlContent) {
        continue
      }

      // Replace the content
      editor.chain().focus().insertContentAt({ from, to }, htmlContent).run()

      // Wait for replacement to complete and get fresh state
      await new Promise((resolve) => {
        requestAnimationFrame(() => {
          // Additional cleanup for any empty list items that might have been created
          if (!editor) {
            resolve(undefined)
            return
          }

          const { state } = editor
          const { doc } = state
          const emptyItems: Array<{ pos: number; size: number }> = []

          // Search around the replacement area for empty list items
          doc.nodesBetween(
            Math.max(0, from - 50),
            Math.min(doc.content.size, to + 50),
            (node, pos) => {
              if (node.type.name === 'listItem') {
                const itemText = node.textContent.trim()
                if (itemText.length === 0 || /^[\u200B\s]*$/.test(itemText)) {
                  emptyItems.push({ pos, size: node.nodeSize })
                  return false
                }
              }
              return true
            }
          )

          if (emptyItems.length > 0) {
            const tr = state.tr
            emptyItems
              .sort((a, b) => b.pos - a.pos)
              .forEach(({ pos, size }) => {
                tr.delete(pos, pos + size)
              })
            editor.view.dispatch(tr)
          }

          resolve(undefined)
        })
      })
    }
  }

  processReplacements().then(() => {
    // Final cleanup pass after all replacements are complete
    // This catches any empty list items that might have been created during the process
    requestAnimationFrame(() => {
      if (!editor) return
      const { state } = editor
      const { doc } = state
      const emptyItems: Array<{ pos: number; size: number }> = []

      // Search the entire document for empty list items (or at least a wide range)
      // Focus on areas where we made replacements
      const searchStart =
        blocks.length > 0
          ? Math.max(
              0,
              Math.min(
                ...blocks.map((b) => Math.min(b.selectionFrom, b.selectionTo))
              ) - 100
            )
          : 0
      const searchEnd =
        blocks.length > 0
          ? Math.min(
              doc.content.size,
              Math.max(
                ...blocks.map((b) => Math.max(b.selectionFrom, b.selectionTo))
              ) + 100
            )
          : doc.content.size

      doc.nodesBetween(searchStart, searchEnd, (node, pos) => {
        if (node.type.name === 'listItem') {
          const itemText = node.textContent.trim()
          if (itemText.length === 0 || /^[\u200B\s]*$/.test(itemText)) {
            emptyItems.push({ pos, size: node.nodeSize })
            return false
          }
        }
        return true
      })

      if (emptyItems.length > 0) {
        const tr = state.tr
        emptyItems
          .sort((a, b) => b.pos - a.pos)
          .forEach(({ pos, size }) => {
            tr.delete(pos, pos + size)
          })
        editor.view.dispatch(tr)
      }
    })
  })

  // Handle extra groups that don't have corresponding blocks
  if (groups.length > blocks.length) {
    const isInList = isSelectionInList()

    const extraHtml = groups
      .slice(blocks.length)
      .map((group) => {
        const rawHtml = buildHtmlFromGroup(group)
        const replacementIsList = groupContainsList(group)

        if (isInList && replacementIsList) {
          // Extract list items to avoid nested lists
          return extractListItems(rawHtml).trim()
        } else if (replacementIsList) {
          // Preserve full list structure
          return rawHtml.trim()
        } else {
          // Extract inline content
          return extractInlineContent(rawHtml).trim()
        }
      })
      .filter(Boolean)
      .join('')
      .trim()

    if (!extraHtml) {
      return
    }

    const lastBlock = blocks[blocks.length - 1]
    const insertPos = Math.max(lastBlock.selectionTo, lastBlock.to)

    editor
      .chain()
      .focus()
      .insertContentAt({ from: insertPos, to: insertPos }, extraHtml)
      .run()
  }
}

const saveReplacedBlocksUsingReplaceMulti = async (
  affectedBlockIds: Array<number | string | null>
) => {
  const documentID = contentStore.document?.id
  if (!documentID) {
    return
  }

  // Wait for editor state to settle after replacement
  // Use nextTick to wait for Vue updates, then additional delay for editor transactions
  await nextTick()
  await new Promise((resolve) => setTimeout(resolve, 500))

  // Get fresh state and serialize all affected blocks to markdown
  // Get state after delay to ensure all updates are complete
  const { state: freshState } = editor

  const replacements: Array<{
    type: string
    content: string
    level?: number
  }> = []
  const resolvedBlockIds: number[] = []

  for (const blockId of affectedBlockIds) {
    if (!blockId) {
      continue
    }

    // Resolve the block ID using block mapper (handle temp IDs)
    const resolvedBlockId = blockMapper.resolveId(blockId)
    if (!resolvedBlockId || typeof resolvedBlockId !== 'number') {
      continue
    }

    // Find the block node by ID - try both original and resolved IDs
    let blockNode: any = null
    freshState.doc.descendants((node: any) => {
      if (node.type.name === 'customBlock' && !blockNode) {
        const nodeId = node.attrs.id
        // Try matching with original blockId (could be string or number)
        const matchesOriginal =
          nodeId === blockId ||
          nodeId === String(blockId) ||
          Number(nodeId) === Number(blockId)
        // Try matching with resolved blockId
        const matchesResolved =
          nodeId === resolvedBlockId ||
          nodeId === String(resolvedBlockId) ||
          Number(nodeId) === Number(resolvedBlockId)

        if (matchesOriginal || matchesResolved) {
          blockNode = node
        }
      }
    })

    if (!blockNode) {
      continue
    }

    // Serialize block content to markdown
    const markdown = customMarkdownSerializer.serialize(blockNode)

    // Get block type and level from node attributes
    let blockType = blockNode.attrs.type || 'Paragraph'
    let level: number | undefined = undefined

    // If type is not set, try to infer from content
    if (!blockType || blockType === 'null') {
      if (blockNode.content.size > 0) {
        const firstChild = blockNode.content.firstChild
        if (firstChild) {
          if (firstChild.type.name === 'heading') {
            blockType = 'Heading'
            level = firstChild.attrs.level || 1
          } else if (
            firstChild.type.name === 'bulletList' ||
            firstChild.type.name === 'orderedList'
          ) {
            blockType = 'List'
          } else {
            blockType = 'Paragraph'
          }
        }
      }
    } else {
      // Use level from attributes if available
      level = blockNode.attrs.level || undefined
    }

    const replacement: any = {
      type: blockType,
      content: markdown
    }

    if (level !== undefined && level !== null) {
      replacement.level = level
    }

    replacements.push(replacement)
    resolvedBlockIds.push(resolvedBlockId)
  }

  if (replacements.length === 0 || resolvedBlockIds.length === 0) {
    return
  }

  try {
    // Call replaceMultiContentDocumentContent
    const responses = await DocumentService.replaceMultiContentDocumentContent(
      documentID,
      {
        page_content_ids: resolvedBlockIds,
        replacements
      }
    )

    // Update block mapper with response data
    resolvedBlockIds.forEach((blockId, index) => {
      if (responses[index]) {
        const response = responses[index]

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

        // Update the block node's ID attribute if it changed
        const { state: updateState } = editor
        let blockPos = -1
        updateState.doc.descendants((node: any, pos: number) => {
          if (
            node.type.name === 'customBlock' &&
            (node.attrs.id === blockId ||
              node.attrs.id === resolvedBlockIds[index]) &&
            blockPos === -1
          ) {
            blockPos = pos
          }
        })

        if (blockPos !== -1) {
          const tr = updateState.tr
          const node = updateState.doc.nodeAt(blockPos)
          if (node && node.attrs.id !== response.id) {
            tr.setNodeMarkup(blockPos, undefined, {
              ...node.attrs,
              id: response.id
            })
            editor.view.dispatch(tr)
          }
        }
      }
    })
  } catch (error) {
    console.error('[saveReplacedBlocksUsingReplaceMulti] Error:', error)
  }
}

const replaceText = async () => {
  if (!editor) return false

  // Save scroll position to restore it later
  const scrollContainer = editor.view.dom.closest('.overflow-auto') || window
  const scrollTop =
    scrollContainer === window
      ? window.scrollY
      : (scrollContainer as HTMLElement).scrollTop

  // Restore the stored selection state if available
  if (aiSelectionState.value) {
    const { from, to } = aiSelectionState.value
    const docSize = editor.state.doc.content.size

    // Clamp to valid range to avoid errors if doc changed
    const clampedFrom = Math.min(Math.max(0, from), docSize)
    const clampedTo = Math.min(Math.max(0, to), docSize)

    // Restore selection before getting block data (without focus to prevent scroll)
    const tr = editor.state.tr.setSelection(
      TextSelection.create(editor.state.doc, clampedFrom, clampedTo)
    )
    editor.view.dispatch(tr)
  }

  const selectionResult = getCurrentSelectedBlockData()
  const replacementResult = detectReplacement(rewriteResult.value)

  if (selectionResult.kind === 'empty' || replacementResult.kind === 'empty') {
    // Remove highlight even if replacement is empty
    removeAISelectionHighlight()
    return false
  }

  // Collect affected block IDs before replacement
  const affectedBlockIds = selectionResult.blocks
    .map((block) => block.blockId)
    .filter((id) => id !== null)

  if (
    selectionResult.kind === 'singleBlock' &&
    replacementResult.kind === 'singleBlock'
  ) {
    insertSingle(selectionResult, replacementResult)
  } else {
    insertMulti(selectionResult, replacementResult)
  }

  // Remove highlight after successful replacement
  removeAISelectionHighlight()

  // Save replaced blocks using replace-multi endpoint
  if (affectedBlockIds.length > 0) {
    await saveReplacedBlocksUsingReplaceMulti(affectedBlockIds)
  }

  // Restore scroll position and collapse selection
  nextTick(() => {
    if (!editor) return

    // Restore scroll position to prevent unwanted scrolling
    const scrollContainer = editor.view.dom.closest('.overflow-auto') || window
    if (scrollContainer === window) {
      window.scrollTo({ top: scrollTop, behavior: 'instant' })
    } else {
      ;(scrollContainer as HTMLElement).scrollTop = scrollTop
    }

    // Collapse selection to remove it after replacement
    const { from } = editor.state.selection
    const collapsedSelection = TextSelection.create(
      editor.state.doc,
      from,
      from
    )
    const tr = editor.state.tr.setSelection(collapsedSelection)
    editor.view.dispatch(tr)
  })

  // Close the menu after insertion
  activeMenu.value = 1

  lastSuccessResult.value = ''
  rewriteResult.value = ''
  newCurrent.value = null
  newSelection.value = null

  return true
}

const rewritePayload = ref(null)
const responseID = ref<string | null>(null)
const newCurrent = ref<string | null>(null)
const newSelection = ref<string | null>(null)
const isMultiRewrite = ref(false)

const rewrite = async (operation: any) => {
  errorMessage.value = ''
  const documentID = contentStore.document?.id
  if (!documentID) return

  // Check if multiple blocks are selected
  const selectedBlocks = getSelectedBlocksData()

  replaceInputEnabled.value = false

  if (selectedBlocks && selectedBlocks.length > 1) {
    let pageContents = selectedBlocks
    if (lastSuccessResult.value) {
      try {
        const lastSuccessResultJson = JSON.parse(lastSuccessResult.value)
        pageContents = selectedBlocks.map((block, index) => {
          return {
            id: block.id,
            selection: lastSuccessResultJson.replacement[index],
            current_content: lastSuccessResultJson.new_current[index]
          }
        })
      } catch (error) {
        console.error('Error parsing last success result:', error)
      }
    }

    // Multi-block rewrite
    isMultiRewrite.value = true
    rewritePayload.value = {
      ...operation,
      response_id: responseID.value,
      page_contents: pageContents
    }

    rewriteResult.value = ''
    activeMenu.value = 3

    DocumentService.rewriteMultiContentDocumentContent(
      documentID,
      rewritePayload.value,
      {
        onDelta: (chunk) => {
          // For multi-rewrite, chunks might be JSON strings or deltas
          // We'll accumulate and parse on final
          rewriteResult.value += chunk
        },
        onResponseID: (text: string) => (responseID.value = text),
        onFinal: (result: any) => {
          // Handle multi-rewrite response
          // The result should contain replacement array and other fields
          rewriteResult.value = JSON.stringify(result)
          replaceInputEnabled.value = true
          lastSuccessResult.value = rewriteResult.value
        },
        onNoOp: (result: any) => {
          if (lastSuccessResult.value) {
            rewriteResult.value = lastSuccessResult.value
          } else {
            rewriteResult.value = ''
          }
          errorMessage.value = result.reason || 'Operation cancelled'
        },
        onDone: () => console.log('✅ multi-rewrite stream finished')
      }
    )
  } else {
    // Single block rewrite (existing logic)
    isMultiRewrite.value = false
    const selection = getSelectedText()
    const { from, to } = editor.state.selection
    const fragment = editor.state.doc.slice(from, to).content
    const selectionHTML = getHTMLFromFragment(fragment, editor.schema)
    const selectionMarkdown = toMarkdown(selectionHTML)

    const blockMarkdown = getCurrentSelectedBlockData()
    const blockID = getSelectionCustomBlockID()

    if (!blockID) return

    rewritePayload.value = {
      ...operation,
      response_id: responseID.value,
      selection: newSelection.value ?? blockMarkdown.blocks[0].selection,
      current_content:
        newCurrent.value ?? blockMarkdown.blocks[0].current_content
    }

    rewriteResult.value = ''
    activeMenu.value = 3

    DocumentService.rewriteContentDocumentContent(
      documentID,
      blockID,
      rewritePayload.value,
      {
        onDelta: (chunk) => {
          rewriteResult.value += chunk
        },
        onResponseID: (text: string) => (responseID.value = text),
        onFinal: (result: any) => {
          replaceInputEnabled.value = true
          rewriteResult.value = result.replacement || ''
          newCurrent.value = result.new_current || null
          newSelection.value = result.replacement || null
          lastSuccessResult.value = rewriteResult.value
        },
        onNoOp: (result: any) => {
          rewriteResult.value = ''
          newCurrent.value = null
          newSelection.value = null
          if (lastSuccessResult.value) {
            rewriteResult.value = lastSuccessResult.value
          } else {
            rewriteResult.value = ''
          }
        },
        onDone: () => console.log('✅ stream finished')
      }
    )
  }
}

onUnmounted(() => {
  discard()
  disableBubbleClickBlocker() // ADDED
})

const discard = () => {
  // Remove highlight when discarding
  if (!editor || editor.isDestroyed) return
  handleClose()
  lastSuccessResult.value = ''
  rewriteResult.value = ''
  newCurrent.value = null
  newSelection.value = null
  activeMenu.value = 1
  isMultiRewrite.value = false
}

const handleClose = () => {
  if (!editor || !editor.view) return

  disableBubbleClickBlocker()
  // Remove highlight when closing
  removeAISelectionHighlight()

  const docSize = editor.state.doc.content.size
  const storedSelection = selectionState.value

  // Use the last known cursor position when available
  const targetPos = storedSelection
    ? Math.min(Math.max(0, storedSelection.to), docSize)
    : editor.state.selection.to

  selectionState.value = null

  // Create a collapsed selection at the stored position
  const collapsedSelection = TextSelection.create(
    editor.state.doc,
    targetPos,
    targetPos
  )

  // Dispatch the transaction to update the selection and focus the editor
  const tr = editor.state.tr.setSelection(collapsedSelection)
  editor.view.dispatch(tr)
  editor.view.focus()
}

watch(activeMenu, (newValue) => {
  if (newValue === 2) {
    responseID.value = null
    newCurrent.value = null
    newSelection.value = null
    isMultiRewrite.value = false

    // Focus input when AI menu becomes active
    nextTick(() => {
      aiBubbleMenuRef.value?.focusInput()
    })
  } else if (newValue === 1 && aiSelectionState.value) {
    // If returning to menu 1 and we have an AI selection, clean it up
    // This handles cases where user navigates away without completing the operation
    removeAISelectionHighlight()
  }
})

const selectionState = ref<{ from: number; to: number } | null>(null)
const aiSelectionState = ref<{ from: number; to: number } | null>(null)

const setSelectionState = (e?: Event) => {
  if (!editor) return
  const { from, to } = editor.state.selection
  // store simple numbers
  selectionState.value = { from, to }
  // optional debug
  // console.debug('saved selection', selectionState.value)
}

const handleAskAIClick = () => {
  if (!editor) return

  const { from, to } = editor.state.selection

  // Only proceed if there's a valid selection
  if (from === to) {
    activeMenu.value = 2
    // Focus input after menu becomes active
    nextTick(() => {
      //aiBubbleMenuRef.value?.focusInput()
    })
    return
  }

  // Store the selection state for AI operation
  aiSelectionState.value = { from, to }

  // Apply highlight to the selected text with a distinct color
  // Use transaction with addToHistory: false to prevent highlights from being in undo history
  const tr = editor.state.tr
  const highlightMarkType = editor.state.schema.marks.highlight

  if (highlightMarkType) {
    // Set metadata BEFORE adding the mark to ensure it's not added to history
    tr.setMeta('addToHistory', false)
    tr.setMeta('uiEvent', true) // Also mark as UI event
    tr.addMark(from, to, highlightMarkType.create({ color: '#eff6ff' }))
    editor.view.dispatch(tr)
  }

  // Focus separately but also without adding to history
  const focusTr = editor.state.tr
  focusTr.setMeta('addToHistory', false)
  focusTr.setMeta('uiEvent', true)
  editor.view.dispatch(focusTr)
  editor.view.focus()

  // Switch to AI input menu
  activeMenu.value = 2

  // Focus input after menu becomes active
  nextTick(() => {
    aiBubbleMenuRef.value?.focusInput()
  })
}

const removeAISelectionHighlight = () => {
  if (!editor) return

  // Remove all highlights from the entire document
  // This approach works for both single and multi-block selections
  const { state } = editor
  const { doc } = state
  const highlightMarkType = state.schema.marks.highlight

  if (!highlightMarkType) {
    aiSelectionState.value = null
    return
  }

  // Remove all highlights without scrolling by using transactions
  // This avoids selecting the entire document which causes scrolling
  const docSize = doc.content.size

  if (docSize > 0) {
    // Use a transaction to remove highlights without changing selection
    const tr = state.tr

    // Set metadata to prevent removal from being added to history
    tr.setMeta('addToHistory', false)
    tr.setMeta('uiEvent', true)

    // Remove all highlight marks from the document
    doc.descendants((node, pos) => {
      if (node.isText && node.marks.length > 0) {
        const hasHighlight = node.marks.some(
          (mark) => mark.type === highlightMarkType
        )
        if (hasHighlight) {
          // Remove highlight mark from this text node
          tr.removeMark(pos, pos + node.nodeSize, highlightMarkType)
        }
      }
    })

    // Dispatch the transaction without changing selection (prevents scrolling)
    editor.view.dispatch(tr)
  }

  // Clear the stored selection state
  aiSelectionState.value = null
}

const restoreEditorState = async () => {
  if (!editor || !selectionState.value) return

  const { from, to } = selectionState.value
  const docSize = editor.state.doc.content.size

  // clamp to valid range to avoid errors if doc changed while input focused
  const clampedFrom = Math.min(Math.max(0, from), docSize)
  const clampedTo = Math.min(Math.max(0, to), docSize)

  // ensure DOM updates have settled (sometimes needed when focus/blur race)
  await nextTick()

  // focus AND set selection — using chain() is convenient
  editor
    .chain()
    .focus()
    .setTextSelection({ from: clampedFrom, to: clampedTo })
    .run()

  // fallback: if that didn't work, low-level dispatch:
  // try {
  //   const { TextSelection } = await import('@tiptap/pm/state') // optional
  //   const sel = TextSelection.create(editor.state.doc, clampedFrom, clampedTo)
  //   const tr = editor.state.tr.setSelection(sel)
  //   editor.view.dispatch(tr)
  //   editor.view.focus()
  // } catch(e) { console.error(e) }

  selectionState.value = null
}

let bubbleClickBlocker: any = null
const isConfirmCloseDialogOpen = ref(false)

watch(
  () => activeMenu.value,
  (m) => {
    console.log('activeMenu changed to:', m)

    if (m === 1 || m === 2 || m === 3) enableBubbleClickBlocker()
    else disableBubbleClickBlocker()
  }
)

// ADDED ↓
function enableBubbleClickBlocker() {
  if (bubbleClickBlocker) return

  bubbleClickBlocker = (event: PointerEvent) => {
    console.log('bubbleClickBlocker')
    const bubble = document.querySelector('.bubble-menu')
    console.log(bubble)
    if (!bubble) return

    // click INSIDE → allow

    if (bubble.contains(event.target as Node)) return

    if (activeMenu.value != 3) {
      return
    }

    // block outside click
    event.stopImmediatePropagation()
    event.preventDefault()

    isConfirmCloseDialogOpen.value = true
  }

  document.addEventListener('pointerdown', bubbleClickBlocker, {
    capture: true
  })
}

function disableBubbleClickBlocker() {
  if (!bubbleClickBlocker) return

  document.removeEventListener('pointerdown', bubbleClickBlocker, {
    capture: true
  })
  bubbleClickBlocker = null
}

const handleAIDiscard = () => {
  isConfirmCloseDialogOpen.value = false
  handleClose()
}
</script>

<template>
  <BubbleMenu
    v-if="editor"
    :editor="editor"
    :options="floatingOpts"
    :should-show="({ state }) => !state.selection.empty">
    <!-- Panel 1 (top) -->
    <div
      v-if="activeMenu === 1"
      class="flex h-10 p-0.5 items-center rounded color-bg shadow-md">
      <button
        class="flex flex-1 p-2 min-w-24 h-9 justify-center items-center gap-2 rounded text-purple-600 hover:opacity-80"
        @click="activeMenu = 2">
        <LucideSparkles
          :size="16"
          :stroke-width="1" />
        Ask AI
      </button>
      <button
        class="flex flex-1 p-2 min-w-24 h-9 justify-center items-center gap-2 rounded text-purple-600 hover:opacity-80"
        @click="fakeReplace">
        Fake Replace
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
      class="">
      <LibraryTiptapExtensionsAIBubbleMenu
        @rewrite="rewrite"
        :top-node="topLevelElement"
        @inputFocus="setSelectionState"
        @inputFocusOut="restoreEditorState"
        @close="handleClose" />
    </div>

    <div
      v-else-if="activeMenu === 3"
      class="">
      <LibraryTiptapExtensionsAIResultMenu
        type="rewrite"
        :result="rewriteResult"
        :is-multi-rewrite="isMultiRewrite"
        @accept="replaceText"
        @tryagain="rewrite(rewritePayload)"
        @discard="discard"
        @customPrompt="rewrite({ operation: 'custom', prompt: $event })"
        @inputFocus="setSelectionState"
        @inputFocusOut="restoreEditorState" />
    </div>
  </BubbleMenu>
</template>

<script lang="ts" setup>
import { ref } from 'vue'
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
 * Extracts inline content from HTML, removing block-level wrappers like <p> tags
 * This is used for single block replacements to avoid creating new lines
 */
const extractInlineContent = (html: string): string => {
  if (!html) return ''

  const trimmed = html.trim()
  if (!trimmed) return ''

  // Create a temporary DOM element to parse HTML
  const tempDiv = document.createElement('div')
  tempDiv.innerHTML = trimmed

  // If the content is wrapped in a single <p> tag, extract its inner content
  if (tempDiv.children.length === 1) {
    const child = tempDiv.children[0]
    // Check for paragraph, heading, or other block-level wrappers
    if (child.tagName === 'P' || child.tagName.match(/^H[1-6]$/)) {
      return child.innerHTML
    }
  }

  // If there are multiple block-level children, we might need to join them
  // But for single block replacement, we typically want just the first one's content
  if (tempDiv.children.length > 0) {
    // If all children are block-level, extract innerHTML from each and join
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
      // For single block replacement, just get the first block's content
      return tempDiv.children[0].innerHTML
    }
  }

  // If it's already inline content or mixed, return as-is
  return trimmed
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

  // For single block replacement, extract inline content to avoid creating new lines
  const rawHtml = buildHtmlFromGroup(replacementGroup)
  const htmlContent = extractInlineContent(rawHtml)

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
    const htmlContent = groups
      .map((group) => buildHtmlFromGroup(group))
      .filter(Boolean)
      .join('')

    if (!htmlContent) {
      return
    }

    const targetBlock = blocks[0]
    const from = Math.min(targetBlock.selectionFrom, targetBlock.selectionTo)
    const to = Math.max(targetBlock.selectionFrom, targetBlock.selectionTo)

    editor.chain().focus().insertContentAt({ from, to }, htmlContent).run()

    return
  }

  const pairCount = Math.min(blocks.length, groups.length)

  const pairs = Array.from({ length: pairCount }, (_, index) => ({
    block: blocks[index],
    group: groups[index]
  }))

  pairs
    .sort((a, b) => b.block.selectionFrom - a.block.selectionFrom)
    .forEach(({ block, group }) => {
      const htmlContent = buildHtmlFromGroup(group)

      if (!htmlContent) {
        return
      }

      const from = Math.min(block.selectionFrom, block.selectionTo)
      const to = Math.max(block.selectionFrom, block.selectionTo)

      editor.chain().focus().insertContentAt({ from, to }, htmlContent).run()
    })

  if (groups.length > blocks.length) {
    const extraHtml = groups
      .slice(blocks.length)
      .map((group) => buildHtmlFromGroup(group))
      .filter(Boolean)
      .join('')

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

const fakeReplace = () => {
  rewriteResult.value = JSON.stringify({
    replacement: [
      '**Information on Calculation Basics:**',
      '**Privately Used Trailer**'
    ],
    did_change: true,
    new_selection_start: 0,
    new_selection_end: 88,
    section_type: ['Paragraph', 'Paragraph'],
    new_current: [
      '**Information on Calculation Basics:**',
      '**Privately Used Trailer**, neu erworbenes Fahrzeug bei der Allianz versichern, keine juristische Person, Geburtsdatum 01.05.1965, Halter:in ist Versicherungsnehmer:in, Postleitzahl 26789 Leer, keine besondere Berufsgruppe, 750 kg zulässiges Gesamtgewicht, offener Kasten, 740 € Kaufpreis, Erstzulassung 06/2022, nicht zugelassen, Standardkennzeichen, kein Selbstbehalt, Angebotsdatum: 08.07.2025'
    ]
  })
  replaceText()
}

const replaceText = () => {
  if (!editor) return false
  console.log('rewriteResult.value:', rewriteResult.value)
  const selectionResult = getCurrentSelectedBlockData()
  console.log('selectionResult:', selectionResult)
  const replacementResult = detectReplacement(rewriteResult.value)
  console.log('replacementResult:', replacementResult)

  if (selectionResult.kind === 'empty' || replacementResult.kind === 'empty') {
    return false
  }

  if (
    selectionResult.kind === 'singleBlock' &&
    replacementResult.kind === 'singleBlock'
  ) {
    insertSingle(selectionResult, replacementResult)
  } else {
    insertMulti(selectionResult, replacementResult)
  }

  // Close the menu after insertion
  activeMenu.value = 1

  return true
}

const rewritePayload = ref(null)
const responseID = ref<string | null>(null)
const newCurrent = ref<string | null>(null)
const newSelection = ref<string | null>(null)
const isMultiRewrite = ref(false)

const rewrite = async (operation: any) => {
  const documentID = contentStore.document?.id
  if (!documentID) return

  // Check if multiple blocks are selected
  const selectedBlocks = getSelectedBlocksData()

  if (selectedBlocks && selectedBlocks.length > 1) {
    // Multi-block rewrite
    isMultiRewrite.value = true
    rewritePayload.value = {
      ...operation,
      response_id: responseID.value,
      page_contents: selectedBlocks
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
          rewriteResult.value = result.replacement
            ? Array.isArray(result.replacement)
              ? JSON.stringify(result)
              : result.replacement
            : JSON.stringify(result)
        },
        onNoOp: (result: any) => {
          rewriteResult.value = ''
          activeMenu.value = 1
          toast({
            title: result.reason || 'Operation cancelled',
            variant: 'destructive'
          })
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
      selection: blockMarkdown.blocks[0].selection,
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
          rewriteResult.value = result.replacement || ''
          newCurrent.value = result.new_current || null
          newSelection.value = result.replacement || null
        },
        onNoOp: (result: any) => {
          rewriteResult.value = ''
          newCurrent.value = null
          newSelection.value = null
          activeMenu.value = 1
          toast({
            title: result.reason || 'Operation cancelled',
            variant: 'destructive'
          })
        },
        onDone: () => console.log('✅ stream finished')
      }
    )
  }
}

onUnmounted(() => {
  discard()
})

const discard = () => {
  activeMenu.value = 1
  isMultiRewrite.value = false
}

const handleClose = () => {
  // Create a collapsed selection (from === to means empty in ProseMirror)
  const { from } = editor.state.selection
  const collapsedSelection = TextSelection.create(editor.state.doc, from, from)

  // Dispatch the transaction to update the selection
  const tr = editor.state.tr.setSelection(collapsedSelection)
  editor.view.dispatch(tr)
}

watch(activeMenu, (newValue) => {
  if (newValue === 2) {
    responseID.value = null
    newCurrent.value = null
    newSelection.value = null
    isMultiRewrite.value = false
  }
})

const selectionState = ref<{ from: number; to: number } | null>(null)

const setSelectionState = (e?: Event) => {
  if (!editor) return
  const { from, to } = editor.state.selection
  // store simple numbers
  selectionState.value = { from, to }
  // optional debug
  // console.debug('saved selection', selectionState.value)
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
</script>

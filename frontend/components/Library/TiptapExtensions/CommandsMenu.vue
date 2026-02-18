<template>
  <div class="commands-menu-wrapper">
    <template v-if="step === 'initial'">
      <div
        class="relative rounded-sm border color-bg shadow-md max-h-[calc(100vh-16px)] overflow-y-auto">
        <div class="w-60 flex flex-col p-1 items-start">
          <nav class="flex flex-col text-sm self-stretch">
            <div
              v-if="menuItems.length === 0"
              class="text-zinc-500 text-xs p-2">
              No matches
            </div>

            <template v-else>
              <template
                v-for="(item, index) in menuItems"
                :key="item.id ?? item.title">
                <div
                  v-if="shouldRenderHeader(index)"
                  class="text-zinc-500 text-xs p-2">
                  {{ headerLabelForCategory(item.category) }}
                </div>

                <button
                  :ref="(el) => setItemEl(el, index)"
                  :class="[
                    'flex p-1.5 items-center gap-2 self-stretch cursor-pointer',
                    index === selectedIndex
                      ? 'color-bg-elevated bg-accent'
                      : 'hover:color-bg-elevated hover:bg-accent'
                  ]"
                  type="button"
                  @mouseenter="selectedIndex = index"
                  @click="selectCommand(item)">
                  <component
                    :is="iconForItem(item)"
                    :size="16"
                    :class="iconClassForItem(item)" />
                  {{ item.title }}
                </button>
              </template>
            </template>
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
        :error-message="errorMessage"
        :is-fallback="isFallback"
        :result-step="resultStep"
        @accept="acceptText"
        @tryagain="generate(generatePayload)"
        @discard="discard"
        @customPrompt="generate({ operation: 'custom', prompt: $event })" />
    </template>
  </div>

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
import { onMounted, nextTick, ref, computed, watch } from 'vue'
import { marked } from 'marked'
import {
  LucideHeading1,
  LucideHeading2,
  LucideHeading3,
  LucideList,
  LucideListOrdered,
  LucidePencil,
  LucidePlay,
  LucideSparkles,
  LucideTable,
  LucideTriangleAlert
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
  },
  items: {
    type: Array,
    required: false,
    default: () => []
  },
  command: {
    type: Function,
    required: false
  },
  query: {
    type: String,
    required: false
  }
})

const { editor } = props

const step = ref('initial')

type CommandsMenuItem = {
  id?: string
  title: string
  category?: string
  command?: (...args: any[]) => any
}

const menuItems = computed<CommandsMenuItem[]>(() => {
  return Array.isArray(props.items) ? (props.items as CommandsMenuItem[]) : []
})

const selectedIndex = ref(0)
const itemEls = ref<HTMLElement[]>([])

function setItemEl(el: any, index: number) {
  if (!el) return
  itemEls.value[index] = el as HTMLElement
}

function headerLabelForCategory(category?: string) {
  if (category === 'ai') return 'Use AI to do more'
  if (category === 'block') return 'Basic blocks'
  return ''
}

function shouldRenderHeader(index: number) {
  if (index === 0) return true
  const prev = menuItems.value[index - 1]
  const curr = menuItems.value[index]
  return prev?.category !== curr?.category
}

function iconForItem(item: CommandsMenuItem) {
  switch (item.id) {
    case 'ask-ai':
      return LucideSparkles
    case 'continue-writing':
      return LucidePlay
    case 'heading-1':
      return LucideHeading1
    case 'heading-2':
      return LucideHeading2
    case 'heading-3':
      return LucideHeading3
    case 'bullet-list':
      return LucideList
    case 'ordered-list':
      return LucideListOrdered
    case 'table':
      return LucideTable
    default:
      return LucidePencil
  }
}

function iconClassForItem(item: CommandsMenuItem) {
  switch (item.id) {
    case 'ask-ai':
      return 'color-icon-magic'
    case 'continue-writing':
      return 'color-icon-interactive'
    default:
      return 'color-icon-muted'
  }
}

function clearQueryAfterSlash() {
  if (!editor) return

  // TipTap suggestion passes `query` as the text after "/".
  // When the menu is open, the cursor is at the end of that query.
  const q = props.query || ''
  if (!q.length) return

  const { state } = editor
  const { from } = state.selection

  // Document looks like: "/{query}", with cursor at the end.
  // So: slashPos = from - query.length - 1
  const slashPos = from - q.length - 1
  const deleteFrom = slashPos + 1

  // Guard against invalid positions
  if (deleteFrom < 0 || deleteFrom >= from) return

  editor
    .chain()
    .focus()
    // Delete only the query text, keep the leading "/"
    .deleteRange({ from: deleteFrom, to: from })
    .run()
}

function selectCommand(item: CommandsMenuItem) {
  if (!item) return

  if (item.id === 'ask-ai') {
    // Remove the letters typed after "/" but keep the trigger itself
    clearQueryAfterSlash()
    step.value = 'ai-suggestions'
    return
  }

  if (item.id === 'continue-writing') {
    // Remove the letters typed after "/" but keep the trigger itself
    clearQueryAfterSlash()
    generate({ operation: 'continue writing' })
    return
  }

  if (typeof props.command === 'function') {
    props.command(item as any)
  }
}

function onKeyDown({ event }: any) {
  if (step.value !== 'initial') return false
  if (!event) return false

  const items = menuItems.value
  if (items.length === 0) return false

  if (event.key === 'ArrowDown') {
    event.preventDefault?.()
    selectedIndex.value = (selectedIndex.value + 1) % items.length
    return true
  }

  if (event.key === 'ArrowUp') {
    event.preventDefault?.()
    selectedIndex.value =
      (selectedIndex.value - 1 + items.length) % items.length
    return true
  }

  if (event.key === 'Enter') {
    event.preventDefault?.()
    const item = items[selectedIndex.value]
    if (!item) return true
    selectCommand(item)
    return true
  }

  return false
}

defineExpose({ onKeyDown })

watch(
  () => menuItems.value,
  (items) => {
    selectedIndex.value = 0
    itemEls.value = new Array(items.length)
  }
)

watch(
  () => selectedIndex.value,
  async (idx) => {
    await nextTick()
    const el = itemEls.value[idx]
    el?.scrollIntoView?.({ block: 'nearest' })
  }
)

// Function to scroll to cursor position when command menu opens
function scrollToCursor() {
  if (!editor) return

  const { state, view } = editor
  const { selection } = state

  try {
    // Find the scroll container (same as in TiptapEditor)
    const scrollContainer = view.dom.closest(
      '.overflow-auto'
    ) as HTMLElement | null
    if (!scrollContainer) return

    // Get cursor position (where the "/" was typed)
    const cursorPos = selection.from
    const coords = view.coordsAtPos(cursorPos)

    // Get the scroll container's bounding rect
    const containerRect = scrollContainer.getBoundingClientRect()

    // Calculate cursor bottom position relative to scroll container
    const cursorBottomRelative =
      coords.bottom - containerRect.top + scrollContainer.scrollTop

    const containerHeight = containerRect.height
    const currentScrollTop = scrollContainer.scrollTop

    // Desired fixed distance between the bottom of the cursor and
    // the top of the visible area (i.e. top of the browser / container)
    const desiredOffsetFromTop = 180 // px; adjust if you want more/less space

    // We want: (cursorBottomRelative - targetScrollTop) === desiredOffsetFromTop
    let targetScrollTop = cursorBottomRelative - desiredOffsetFromTop

    // Clamp scroll position to valid range
    targetScrollTop = Math.max(
      0,
      Math.min(targetScrollTop, scrollContainer.scrollHeight - containerHeight)
    )

    const scrollDifference = Math.abs(targetScrollTop - currentScrollTop)
    if (scrollDifference < 1) {
      return
    }

    scrollContainer.scrollTo({
      top: targetScrollTop,
      behavior: 'smooth'
    })
  } catch (error) {
    // Silently handle errors
  }
}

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
    case 'table':
      // TODO: Implement table creation
      const tableHtml = [
        '<table><tbody>',
        '<tr><td><p></p></td><td><p></p></td><td><p></p></td></tr>',
        '<tr><td><p></p></td><td><p></p></td><td><p></p></td></tr>',
        '<tr><td><p></p></td><td><p></p></td><td><p></p></td></tr>',
        '</tbody></table>'
      ].join('')

      chain.insertContent(tableHtml).run()
      break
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
const errorMessage = ref('')
const resultStep = ref(0)
const lastSuccessResult = ref('')
const generatePayload = ref(null)
const responseID = ref<string | null>(null)
const generatedResult = ref('')
const replaceInputEnabled = ref(false)
const newCurrent = ref<string | null>(null)
const isFallback = ref(false)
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
  errorMessage.value = ''
  isFallback.value = false
  step.value = 'ai-result'
  resultStep.value = 1

  DocumentService.generateContentDocumentContent(
    documentID,
    blockID,
    generatePayload.value,
    {
      onDelta: (chunk) => {
        generatedResult.value += chunk
      },
      onResponseID: (text: string) => (responseID.value = text),
      onSegmentDone: () => {
        resultStep.value = 2
      },
      onFinal: (result: any) => {
        generatedResult.value = result.replacement
          ? Array.isArray(result.replacement)
            ? JSON.stringify(result)
            : result.replacement
          : JSON.stringify(result)
        newCurrent.value = result.new_current
        lastSuccessResult.value = generatedResult.value
        replaceInputEnabled.value = true
        isFallback.value = result.is_fallback || false
        if (isFallback.value) {
          errorMessage.value = result.report.details || 'Validation failed'
          resultStep.value = 3
        } else {
          errorMessage.value = ''
          resultStep.value = 0
        }
      },
      onNoOp: (result: any) => {
        if (lastSuccessResult.value) {
          generatedResult.value = lastSuccessResult.value
        } else {
          generatedResult.value = ''
        }
        errorMessage.value = result.reason || 'Operation cancelled'
        resultStep.value = 0
      },
      onDone: () => {}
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

  // Parse HTML to determine content node structure
  const tempDiv = document.createElement('div')
  tempDiv.innerHTML = htmlContent

  let contentNode: any

  if (blockType === 'List') {
    // For lists, parse the HTML to get list structure
    const listElement = tempDiv.querySelector('ul, ol')

    if (listElement) {
      const isOrderedList = listElement.tagName === 'OL'
      const listItems = listElement.querySelectorAll('li')

      // Create listItem nodes for each item
      const listItemNodes = Array.from(listItems).map((li) => {
        const liText = li.textContent || ''
        return state.schema.nodes.listItem.create(
          {},
          state.schema.nodes.paragraph.create({}, state.schema.text(liText))
        )
      })

      // Create the appropriate list node
      if (isOrderedList) {
        contentNode = state.schema.nodes.orderedList.create({}, listItemNodes)
      } else {
        contentNode = state.schema.nodes.bulletList.create({}, listItemNodes)
      }
    } else {
      // Fallback: create empty paragraph if no list found
      contentNode = state.schema.nodes.paragraph.create()
    }
  } else if (blockType === 'Heading' && level) {
    // For headings, create heading node with text
    const textContent = tempDiv.textContent || ''
    contentNode = state.schema.nodes.heading.create(
      { level },
      state.schema.text(textContent)
    )
  } else {
    // For paragraphs, create paragraph node
    // We'll insert content after if needed
    contentNode = state.schema.nodes.paragraph.create()
  }

  // Create the new block node with the appropriate content node
  const newNode = state.schema.nodes.customBlock.create(attrs, [contentNode])

  // Create transaction to insert the new block at root level
  const tr = state.tr.insert(rootInsertPos, newNode)

  // Apply the transaction first
  view.dispatch(tr.scrollIntoView())

  // For lists and headings, content is already in the node structure
  // For paragraphs, we need to insert the text content
  if (blockType === 'List' || blockType === 'Heading') {
    // Set selection at the end of the inserted block
    const newPos = rootInsertPos + newNode.nodeSize
    requestAnimationFrame(() => {
      editor
        .chain()
        .focus()
        .setTextSelection({ from: newPos, to: newPos })
        .run()
    })
    return newPos
  } else {
    // For paragraphs, insert text content
    const newPos = rootInsertPos + 2 // After customBlock and paragraph opening
    requestAnimationFrame(() => {
      const textContent = tempDiv.textContent || ''
      if (textContent.trim()) {
        editor
          .chain()
          .focus()
          .setTextSelection({ from: newPos, to: newPos })
          .insertContent(textContent)
          .run()
      }
    })
    return newPos
  }
}

/**
 * Inserts multiple blocks of content at the current cursor position
 * For insertion (not replacement) - used in CommandsMenu
 */
const insertMulti = (replacementResult: ReplacementDetectionResult): void => {
  if (!editor) return

  const removeTrailingEmptyParagraphAtDocEnd = () => {
    if (!editor) return

    const { state } = editor
    const { doc } = state

    // Don't risk leaving an empty doc
    if (doc.childCount < 2) return

    const last = doc.lastChild
    if (!last) return
    if (last.type.name !== 'paragraph') return
    if (last.textContent.trim().length > 0) return

    let lastPos = -1
    doc.descendants((node: any, pos: number, parent: any) => {
      if (parent === doc && node === last && lastPos === -1) {
        lastPos = pos
      }
    })

    if (lastPos === -1) return

    try {
      const tr = state.tr.delete(lastPos, lastPos + last.nodeSize)
      if (tr.steps.length > 0) {
        editor.view.dispatch(tr)
      }
    } catch (e) {
      // ignore
    }
  }

  const { groups } = replacementResult

  if (!groups.length) {
    return
  }

  const { state } = editor
  const { selection } = state
  const { from, to } = selection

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

    requestAnimationFrame(() => {
      removeTrailingEmptyParagraphAtDocEnd()
    })
  } else {
    // Multiple blocks insertion
    // Process all blocks using the same logic - no special handling for first block

    // Find the insertion position (after the current block containing cursor)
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

    let startInsertPos: number
    if (cursorBlockPos !== -1 && cursorBlockNode) {
      startInsertPos = cursorBlockPos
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
        startInsertPos = lastBlockPos + lastBlockNode.nodeSize
      } else {
        startInsertPos = state.doc.content.size
      }
    }

    // Process all blocks starting from the insertion position
    processRemainingBlocks(groups, startInsertPos - 1)
  }
}

const processRemainingBlocks = async (
  remainingGroups: ReplacementGroup[],
  startInsertPos: number
) => {
  if (remainingGroups.length === 0) return

  const currentBlockID = getSelectionCustomBlockID()
  const blocksToCreate: Array<{
    tempId: string
    htmlContent: string
    blockType: string
    level?: number
  }> = []

  // Prepare all blocks to insert
  let currentPos = startInsertPos

  for (let index = 0; index < remainingGroups.length; index++) {
    // Get fresh state before each insertion
    const { state: currentState } = editor

    const group = remainingGroups[index]
    const rawHtml = buildHtmlFromGroup(group)
    const replacementIsList = groupContainsList(group)

    if (!rawHtml.trim()) {
      continue
    }

    let htmlContent = ''
    let blockType = 'Paragraph'
    let level: number | undefined

    // Use the same content extraction logic as BubbleMenu.vue's insertMulti
    if (replacementIsList) {
      htmlContent = rawHtml.trim()
      blockType = 'List'
    } else {
      htmlContent = extractInlineContent(rawHtml)
      // Determine block type from first block in group (for headings)
      if (group.blocks.length > 0) {
        const firstBlock = group.blocks[0]
        if (firstBlock.type === 'heading') {
          blockType = 'Heading'
          level = firstBlock.level
        }
      }
    }

    // Skip if content is empty after extraction
    if (!htmlContent.trim()) {
      continue
    }

    // Create temp ID
    const tempId = `temp-${Date.now()}-${index}-${Math.random()
      .toString(36)
      .substr(2, 9)}`

    // Ensure we're at root level using fresh state
    try {
      const $pos = currentState.doc.resolve(currentPos)
      // If inside a customBlock, move after it
      for (let d = $pos.depth; d >= 1; d--) {
        const parentNode = $pos.node(d)
        if (parentNode.type.name === 'customBlock') {
          const blockStart = $pos.start(d)
          currentPos = blockStart + parentNode.nodeSize
          break
        }
      }
    } catch (e) {
      // If resolution fails, use position as-is
    }

    // Validate position
    if (currentPos > currentState.doc.content.size) {
      currentPos = currentState.doc.content.size
    }

    // Create attributes for the customBlock
    const attrs: Record<string, any> = {
      id: tempId,
      type: blockType
    }

    if (blockType === 'Heading' && level) {
      attrs.level = level
    }

    // Parse HTML to create content node
    // Use the editor's parser to convert HTML to nodes
    const tempDiv = document.createElement('div')
    tempDiv.innerHTML = htmlContent

    // Create content node based on block type
    let contentNode: any
    if (blockType === 'Heading' && level) {
      // For headings, create a heading node with text
      const textContent = tempDiv.textContent || ''
      contentNode = currentState.schema.nodes.heading.create(
        { level },
        currentState.schema.text(textContent)
      )
    } else if (blockType === 'List') {
      // For lists, parse the HTML to get list structure
      // Find ul or ol elements in the HTML
      const listElement = tempDiv.querySelector('ul, ol')

      if (listElement) {
        const isOrderedList = listElement.tagName === 'OL'
        const listItems = listElement.querySelectorAll('li')

        // Create listItem nodes for each item
        const listItemNodes = Array.from(listItems).map((li) => {
          // Extract text content from list item (handles nested content)
          const liText = li.textContent || ''

          // Create paragraph node with text content
          // For now, we'll use plain text. If you need to preserve formatting,
          // you'd need to parse the HTML more carefully
          return currentState.schema.nodes.listItem.create(
            {},
            currentState.schema.nodes.paragraph.create(
              {},
              currentState.schema.text(liText)
            )
          )
        })

        // Create the appropriate list node
        if (isOrderedList) {
          contentNode = currentState.schema.nodes.orderedList.create(
            {},
            listItemNodes
          )
        } else {
          contentNode = currentState.schema.nodes.bulletList.create(
            {},
            listItemNodes
          )
        }
      } else {
        // Fallback: if no list element found, create empty paragraph
        contentNode = currentState.schema.nodes.paragraph.create()
      }
    } else {
      // For paragraphs, create paragraph with text
      const textContent = tempDiv.textContent || ''
      contentNode = currentState.schema.nodes.paragraph.create(
        {},
        currentState.schema.text(textContent)
      )
    }

    // Create the customBlock node
    const customBlockNode = currentState.schema.nodes.customBlock.create(
      attrs,
      [contentNode]
    )

    // Insert using insertContentAt with the node structure
    // Tiptap's insertContentAt can accept ProseMirror nodes
    editor
      .chain()
      .focus()
      .insertContentAt({ from: currentPos, to: currentPos }, customBlockNode)
      .run()

    // Store block info for bulk save
    blocksToCreate.push({
      tempId,
      htmlContent,
      blockType,
      level
    })

    // Update currentPos for next block - the node size is known
    currentPos += customBlockNode.nodeSize

    // Small delay to ensure insertion completes
    await new Promise((resolve) => setTimeout(resolve, 50))
  }

  // Cleanup: Remove any empty custom blocks that might have been created at the end
  requestAnimationFrame(() => {
    if (!editor) return
    const { state } = editor
    const { doc } = state

    // Find the last few custom blocks to check for empty ones at the end
    const allBlocks: Array<{ pos: number; size: number; node: any }> = []

    doc.descendants((node: any, pos: number) => {
      if (node.type.name === 'customBlock') {
        allBlocks.push({ pos, size: node.nodeSize, node })
      }
    })

    // Sort by position descending (last blocks first)
    allBlocks.sort((a, b) => b.pos - a.pos)

    // Check the last few blocks (up to 3) for empty ones
    const emptyBlocks: Array<{ pos: number; size: number }> = []
    for (let i = 0; i < Math.min(3, allBlocks.length); i++) {
      const { pos, node } = allBlocks[i]

      // Check if the block is empty (only has empty paragraph or no content)
      const hasContent =
        node.content.size > 0 &&
        node.content.content.some((child: any) => {
          if (child.type.name === 'paragraph') {
            return child.textContent.trim().length > 0
          }
          if (child.type.name === 'heading') {
            return child.textContent.trim().length > 0
          }
          // For lists, check if there are any list items with content
          if (
            child.type.name === 'bulletList' ||
            child.type.name === 'orderedList'
          ) {
            return child.content.size > 0
          }
          return true
        })

      if (!hasContent) {
        emptyBlocks.push({ pos, size: node.nodeSize })
      } else {
        // Stop checking once we find a block with content
        break
      }
    }

    // Remove empty blocks from the end
    if (emptyBlocks.length > 0) {
      const tr = state.tr
      emptyBlocks.forEach(({ pos, size }) => {
        try {
          tr.delete(pos, pos + size)
        } catch (e) {
          // Ignore errors if block was already deleted
        }
      })

      if (tr.steps.length > 0) {
        editor.view.dispatch(tr)
      }
    }

    // Also remove a trailing top-level empty paragraph (seen after acceptText)
    try {
      const last = doc.lastChild
      if (last && doc.childCount >= 2 && last.type.name === 'paragraph') {
        const isEmpty = last.textContent.trim().length === 0
        if (isEmpty) {
          let lastPos = -1
          doc.descendants((node: any, pos: number, parent: any) => {
            if (parent === doc && node === last && lastPos === -1) {
              lastPos = pos
            }
          })
          if (lastPos !== -1) {
            const tr2 = editor.state.tr.delete(lastPos, lastPos + last.nodeSize)
            if (tr2.steps.length > 0) {
              editor.view.dispatch(tr2)
            }
          }
        }
      }
    } catch (e) {
      // ignore
    }
  })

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
    return
  }

  if (!currentBlockId) {
    return
  }

  // Resolve the block ID using block mapper (handle temp IDs)
  const resolvedBlockId = blockMapper.resolveId(currentBlockId)

  if (!resolvedBlockId || typeof resolvedBlockId !== 'number') {
    return
  }

  // Get block data from block mapper to get position
  const currentBlock = blockMapper.getBlockById(resolvedBlockId)
  if (!currentBlock) {
    return
  }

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
    return
  }

  try {
    // Call replaceMultiContentDocumentContent

    const responses = await DocumentService.replaceMultiContentDocumentContent(
      documentID,
      {
        page_content_ids: [resolvedBlockId],
        replacements
      }
    )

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
      }
    })
  } catch (error) {
    console.error('[saveBlocksUsingReplaceMulti] Error:', error)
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
  deleteSlash()
  step.value = 'initial'
}

const fakeReplacement = () => {
  generatedResult.value = JSON.stringify({
    replacement: [
      '### Enhancing Your Home Insurance Experience',
      'Choosing the right home insurance policy is essential to ensure your home and belongings are protected against unforeseen events. With Allianz, you can enjoy a **15% discount** when purchasing a new home insurance policy online. This offer includes our **5% multi-policy discount** for existing customers, making it an ideal opportunity to secure comprehensive coverage at an attractive price.',
      '#### Understanding Your Coverage Options',
      "When selecting a home insurance policy, it's important to understand the different coverage options available. Allianz offers various plans that can be tailored to fit your specific needs. Consider these key aspects:",
      '- **Basic Protection**: Covers standard risks such as fire, theft, and water damage. Ensure your policy reflects the replacement value of your belongings.\n- **Enhanced Protection**: Includes additional safeguards like natural disaster coverage and accidental damage.\n- **Valuable Items Coverage**: Protects high-value items like jewelry or art. Assess whether you need additional coverage for these assets.',
      '#### Making the Most of Your Policy',
      'To maximize your benefits and ensure full protection, consider the following steps:',
      '1. **Regularly Review Your Coverage**: As your home and personal belongings change, update your policy to reflect new values.\n2. **Utilize Discounts**: Take advantage of multi-policy discounts by bundling different types of insurance.\n3. **Understand Exclusions**: Familiarize yourself with what is not covered to avoid surprises during claims.',
      '#### Next Steps',
      'To get started with your Allianz home insurance policy, visit our website or contact your local Allianz representative for personalized assistance. We are committed to helping you find the best insurance solutions to protect your home and lifestyle.'
    ],
    did_generate: true,
    new_selection_start: 0,
    new_selection_end: 1843,
    section_type: [
      'Heading',
      'Paragraph',
      'Heading',
      'Paragraph',
      'List',
      'Heading',
      'Paragraph',
      'List',
      'Heading',
      'Paragraph'
    ],
    new_current: [
      '### Enhancing Your Home Insurance Experience',
      'Choosing the right home insurance policy is essential to ensure your home and belongings are protected against unforeseen events. With Allianz, you can enjoy a **15% discount** when purchasing a new home insurance policy online. This offer includes our **5% multi-policy discount** for existing customers, making it an ideal opportunity to secure comprehensive coverage at an attractive price.',
      '#### Understanding Your Coverage Options',
      "When selecting a home insurance policy, it's important to understand the different coverage options available. Allianz offers various plans that can be tailored to fit your specific needs. Consider these key aspects:",
      '- **Basic Protection**: Covers standard risks such as fire, theft, and water damage. Ensure your policy reflects the replacement value of your belongings.\n- **Enhanced Protection**: Includes additional safeguards like natural disaster coverage and accidental damage.\n- **Valuable Items Coverage**: Protects high-value items like jewelry or art. Assess whether you need additional coverage for these assets.',
      '#### Making the Most of Your Policy',
      'To maximize your benefits and ensure full protection, consider the following steps:',
      '1. **Regularly Review Your Coverage**: As your home and personal belongings change, update your policy to reflect new values.\n2. **Utilize Discounts**: Take advantage of multi-policy discounts by bundling different types of insurance.\n3. **Understand Exclusions**: Familiarize yourself with what is not covered to avoid surprises during claims.',
      '#### Next Steps',
      'To get started with your Allianz home insurance policy, visit our website or contact your local Allianz representative for personalized assistance. We are committed to helping you find the best insurance solutions to protect your home and lifestyle.'
    ]
  })
  acceptText()
}

let bubbleClickBlocker: any = null
const isConfirmCloseDialogOpen = ref(false)

watch(
  () => step.value,
  (m) => {
    if (m === 'ai-result' || m === 'ai-suggestions') enableBubbleClickBlocker()
    else disableBubbleClickBlocker()
  }
)

// ADDED ↓
function enableBubbleClickBlocker() {
  if (bubbleClickBlocker) return

  bubbleClickBlocker = (event: PointerEvent) => {
    const bubble = document.querySelector('.commands-menu-wrapper')
    if (!bubble) return

    // click INSIDE → allow

    if (bubble.contains(event.target as Node)) return

    if (step.value != 'ai-result') {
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
  discard()
}

// Scroll to cursor position when command menu opens
onMounted(() => {
  // Use nextTick to ensure DOM is ready
  nextTick(() => {
    requestAnimationFrame(() => {
      scrollToCursor()
    })
  })
})
</script>

<style scoped>
.commands-menu-wrapper {
  /* Ensure the wrapper can grow to fit content */
  display: flex;
  flex-direction: column;
}

/* Ensure smooth scrolling when content overflows */
.commands-menu-wrapper :deep(.relative) {
  scrollbar-width: thin;
  scrollbar-color: rgba(0, 0, 0, 0.2) transparent;
}

.commands-menu-wrapper :deep(.relative)::-webkit-scrollbar {
  width: 6px;
}

.commands-menu-wrapper :deep(.relative)::-webkit-scrollbar-track {
  background: transparent;
}

.commands-menu-wrapper :deep(.relative)::-webkit-scrollbar-thumb {
  background-color: rgba(0, 0, 0, 0.2);
  border-radius: 3px;
}
</style>

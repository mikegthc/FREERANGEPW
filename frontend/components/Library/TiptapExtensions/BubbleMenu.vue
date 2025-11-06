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
        :result="replacementResult"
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
import { insertEditorContent } from '~/utils/editor'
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

const replacementResult = ref('')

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

const getCurrentCustomBlockMarkdown = (): string => {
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

// Computed property to track selected blocks
const selectedBlocksData = computed(() => {
  return getSelectedBlocksData()
})

const replaceText = (newText: string | string[]) => {
  if (!editor) return false

  const { state, view } = editor
  const { selection } = state
  const { from, to } = selection

  // Delete the current selection
  if (!selection.empty) {
    editor.chain().focus().deleteRange({ from, to }).run()
  }

  // Get document ID for multi-block insertion support
  const documentID = contentStore.document?.id

  // Handle both string and array (for multi-rewrite, but we'll process it later)
  const textToInsert = Array.isArray(newText) ? newText[0] : newText

  // Insert the markdown content using insertEditorContent
  // This will handle markdown parsing and multi-block insertion
  insertEditorContent(editor, textToInsert, 'markdown', documentID)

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

    replacementResult.value = ''
    activeMenu.value = 3

    DocumentService.rewriteMultiContentDocumentContent(
      documentID,
      rewritePayload.value,
      {
        onDelta: (chunk) => {
          // For multi-rewrite, chunks might be JSON strings or deltas
          // We'll accumulate and parse on final
          replacementResult.value += chunk
        },
        onResponseID: (text: string) => (responseID.value = text),
        onFinal: (result: any) => {
          // Handle multi-rewrite response
          // The result should contain replacement array and other fields
          replacementResult.value = result.replacement
            ? Array.isArray(result.replacement)
              ? JSON.stringify(result)
              : result.replacement
            : JSON.stringify(result)
        },
        onNoOp: (result: any) => {
          replacementResult.value = ''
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

    const blockMarkdown = getCurrentCustomBlockMarkdown()
    const blockID = getSelectionCustomBlockID()

    if (!blockID) return

    rewritePayload.value = {
      ...operation,
      response_id: responseID.value,
      selection: newSelection.value ?? selectionMarkdown,
      current_content: newCurrent.value ?? blockMarkdown
    }

    replacementResult.value = ''
    activeMenu.value = 3

    DocumentService.rewriteContentDocumentContent(
      documentID,
      blockID,
      rewritePayload.value,
      {
        onDelta: (chunk) => {
          replacementResult.value += chunk
        },
        onResponseID: (text: string) => (responseID.value = text),
        onFinal: (result: any) => {
          replacementResult.value = result.replacement || ''
          newCurrent.value = result.new_current || null
          newSelection.value = result.replacement || null
        },
        onNoOp: (result: any) => {
          replacementResult.value = ''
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

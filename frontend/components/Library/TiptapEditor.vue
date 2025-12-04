<template>
  <div class="flex-1 editor-container relative h-full flex flex-col">
    <LibraryTiptapExtensionsMenu
      v-if="editor && false"
      :editor="(editor as Editor)" />
    <LibraryTiptapExtensionsBubbleMenu
      :editor="(editor as Editor)"
      @scroll-to-selection="handleScrollToSelection"
      v-if="editor" />

    <div
      class="overflow-auto"
      ref="scrollContainer">
      <DocumentContentMetadata :metadata="metadata" />

      <div class="flex flex-col flex-1 px-px color-bg">
        <div class="flex justify-center">
          <div
            class="mx-auto max-w-[932px] px-4 py-6 pb-[500px] flex-1 flex flex-col gap-12 print:ml-0 print:max-w-[816px] print:min-w-[816px] relative"
            ref="editorContainer">
            <div class="pl-12">
              <EditorContent
                :editor="(editor as Editor)"
                id="tiptap_editor" />
            </div>
            <div
              class="tag-layer absolute top-0 left-0 pointer-events-none text-zinc-500 text-sm h-full w-12">
              <div
                v-for="tag in tags"
                :key="tag.id"
                class="absolute pointer-events-auto"
                :style="{ left: 16 + 'px', top: tag.y + 8 + 'px' }">
                <span>{{ tag.tagName }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Editor, EditorContent } from '@tiptap/vue-3'
import StarterKit from '@tiptap/starter-kit'
import { Table } from '@tiptap/extension-table'
import { TableRow } from '@tiptap/extension-table-row'
import { TableCell } from '@tiptap/extension-table-cell'
import { TableHeader } from '@tiptap/extension-table-header'
import { Highlight } from '@tiptap/extension-highlight'
import { ImageBlock } from './TiptapExtensions/ImageBlock'
import throttle from 'lodash-es/throttle'

import type { ContentBlock, ContentMetadata } from '~/types/content'
import {
  CustomBlock,
  PreventRootBlockDelete,
  FilterHighlightFromHistory
} from './TiptapExtensions/CustomExtensions'
import Commands from './TiptapExtensions/commands.js'
import createSuggestion from './TiptapExtensions/suggestion.js'

import { convertJsonToTiptap } from '~/utils/jsonToTiptap'
import { convertTiptapToJson } from '~/utils/tiptapToJson'
import { useBlockMapperStore } from '~/store/blockMapper'
import { useContentStore } from '~/store/content'
import { useBlockSyncQueueStore } from '~/store/blockSyncQueue'
import { first } from 'lodash-es'
import { useSeoStructureStore } from '~/store/seoStructure'

interface Props {
  content: ContentBlock[]
  metadata: ContentMetadata
}

interface TagItem {
  id: string
  tagName: string
  x: number
  y: number
}

const props = defineProps<Props>()

const editor = ref<Editor | null>(null)
const editorContainer = ref<HTMLElement | null>(null)
const scrollContainer = ref<HTMLElement | null>(null)
const tags = reactive<TagItem[]>([])
const blockMapper = useBlockMapperStore()
const contentStore = useContentStore()
const seoStructureStore = useSeoStructureStore()
const syncQueue = useBlockSyncQueueStore()

function updateElementPositions() {
  console.log('updateElementPositions')
  if (!editorContainer.value || !editor.value) return

  const newTags: TagItem[] = []

  const elements = editorContainer.value.querySelectorAll(
    '.ProseMirror .customBlock'
  )

  const containerRect = editorContainer.value.getBoundingClientRect()

  elements.forEach((el) => {
    const rect = el.getBoundingClientRect()
    const x = rect.left - containerRect.left
    const y = rect.top - containerRect.top

    const firstChild = el.firstElementChild as HTMLElement | null

    let tagName = firstChild ? firstChild.tagName.toLowerCase() : 'empty'

    if (firstChild?.classList.contains('tableWrapper')) {
      tagName = 'table'
    }

    if (firstChild && firstChild.getAttribute('data-block-tag-name') != null) {
      tagName = firstChild.getAttribute('data-block-tag-name') as string
    }

    const id = el.getAttribute('data-block-id') || ''
    newTags.push({ id, tagName, x, y })
  })

  // Replace old tags
  tags.splice(0, tags.length, ...newTags)
}

const updateElementPositionsThrottled = throttle(updateElementPositions, 100)

// Function to scroll to selected text position
function scrollToSelection() {
  if (!editor.value || !scrollContainer.value) {
    return
  }

  const { state, view } = editor.value
  const { selection } = state

  // Only scroll when there is an actual (non-collapsed) selection
  if (selection.empty) {
    return
  }

  try {
    // Use ProseMirror's coordinates for the end of the selection.
    // This is more reliable than window.getSelection(), especially when focus
    // moves to the AI input field.
    const coords = view.coordsAtPos(selection.to)

    // Work relative to the scroll container (the element with overflow-auto)
    const containerRect = scrollContainer.value.getBoundingClientRect()

    // Position of the selection bottom in the editor "content coordinates"
    const selectionBottomRelative =
      coords.bottom - containerRect.top + scrollContainer.value.scrollTop

    const containerHeight = containerRect.height
    const currentScrollTop = scrollContainer.value.scrollTop

    // Desired fixed distance between the bottom of the selection and
    // the top of the visible area (i.e. top of the browser / container)
    const desiredOffsetFromTop = 180 // px; adjust if you want more/less space

    // We want: (selectionBottomRelative - targetScrollTop) === desiredOffsetFromTop
    let targetScrollTop = selectionBottomRelative - desiredOffsetFromTop

    // Clamp scroll position to valid range
    targetScrollTop = Math.max(
      0,
      Math.min(
        targetScrollTop,
        scrollContainer.value.scrollHeight - containerHeight
      )
    )

    const scrollDifference = Math.abs(targetScrollTop - currentScrollTop)
    if (scrollDifference < 1) {
      return
    }

    scrollContainer.value.scrollTo({
      top: targetScrollTop,
      behavior: 'smooth'
    })
  } catch (error) {
    // Silently handle errors
  }
}

// Handler for scroll event from bubble menu
function handleScrollToSelection() {
  // Use nextTick to ensure DOM is updated
  nextTick(() => {
    requestAnimationFrame(() => {
      scrollToSelection()
    })
  })
}

// Throttled scroll function to avoid excessive scrolling
const scrollToSelectionThrottled = throttle(scrollToSelection, 150)

// Throttled function to save editor state and trigger queue
const saveEditorState = throttle((editor: Editor | null) => {
  if (!editor) return

  // Convert editor content to ContentBlock array
  const blocks = convertTiptapToJson(editor)

  // Update state in store
  contentStore.updateEditorState(blocks)

  //Update seo structure issues
  seoStructureStore.calculateIssues()
  seoStructureStore.calculateKeywordDensitiesAndCounts()

  // Queue is already being triggered per-block via CustomBlock's addNodeView
  // This ensures the full state is also stored
}, 500) as (editor: Editor) => void

// Initialize editor
onMounted(() => {
  // Convert all content to HTML with customBlock attributes
  const htmlContent = convertJsonToTiptap(props.content)

  // Seed block data map for O(1) lookups
  blockMapper.initializeBlocks(props.content)

  // Initialize ordered IDs from content
  const initialIds = props.content.map((block) => block.id)
  blockMapper.setOrderedIds(initialIds)

  // Initialize editor state in store
  contentStore.updateEditorState(props.content)

  editor.value = new Editor({
    extensions: [
      StarterKit.configure({
        link: {
          openOnClick: false
        }
      }),
      Highlight.configure({
        multicolor: true
      }),
      CustomBlock,
      PreventRootBlockDelete,
      FilterHighlightFromHistory,
      Commands.configure({
        suggestion: createSuggestion({
          onItemSelected: (data: any, editor: any) => {
            // Handle the selected command item here
            // You can access data.item.title, data.index, etc.
          },
          onItemData: (data: any, editor: any) => {
            // Handle additional data here
          }
        })
      }),
      Table.configure({
        resizable: true
      }),
      TableRow,
      TableHeader,
      TableCell,
      ImageBlock.configure({
        HTMLAttributes: {
          class: 'editor-image'
        }
      })
    ],
    content: htmlContent,
    editorProps: {
      handleClick(view, pos, event) {
        const target = event.target as HTMLElement
        const link = target.closest('a')
        if (link && !event.metaKey && !event.ctrlKey) {
          event.preventDefault()
          return true
        }
        return false
      }
    }
  })

  nextTick(() => {
    requestAnimationFrame(() => updateElementPositions())
  })

  // Update on content change
  if (editor.value) {
    const currentEditor = editor.value as Editor
    currentEditor.on('update', () => {
      requestAnimationFrame(() => updateElementPositionsThrottled())

      // keep ordered ids in mapper synced with current DOM order
      const ids: Array<string | number> = []
      const elements =
        editorContainer.value?.querySelectorAll('.ProseMirror .customBlock') ||
        []
      elements.forEach((el) => {
        const id = el.getAttribute('data-block-id') || ''
        ids.push(id)
      })
      blockMapper.setOrderedIds(ids)

      // Save editor state on every change
      // Queue is already being triggered per-block via CustomBlock's addNodeView
      saveEditorState(currentEditor)
    })
  }

  window.addEventListener('resize', updateElementPositionsThrottled)
  window.addEventListener('scroll', updateElementPositionsThrottled, true)
})

// Cleanup
onBeforeUnmount(() => {
  const currentEditor = editor.value as Editor | null
  if (currentEditor) {
    // Save final state before destroying
    const finalBlocks = convertTiptapToJson(currentEditor)
    contentStore.updateEditorState(finalBlocks)
    currentEditor.destroy()
  }
  window.removeEventListener('resize', updateElementPositionsThrottled)
  window.removeEventListener('scroll', updateElementPositionsThrottled, true)
})

// Expose helper(s) to parent components
const getEditorHTML = () => {
  return editor.value ? editor.value.getHTML() : ''
}

defineExpose({ getEditorHTML })
</script>

<style>
.editor-container {
  border-radius: 0.375rem;
  padding: 0;
}

.editor-container .tiptap {
  min-height: 200px;
  outline: none;
  margin-bottom: 1rem;
  padding: 1rem;
  border: none;
}

.editor-container .tiptap.ProseMirror {
  outline-color: transparent;
}

.editor-container .markdown-preview {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 0.375rem;
  padding: 1rem;
  margin-top: 1rem;
}

.editor-container #tiptap_editor > .tiptap > * {
  display: none;
}

.editor-container #tiptap_editor > .tiptap > .customBlock {
  display: block;
}

/* Match selection color with highlight color */
.editor-container .tiptap ::selection {
  background-color: #b4d7fe;
  color: inherit;
}

.editor-container .tiptap ::-moz-selection {
  background-color: #b4d7fe;
  color: inherit;
}

/* Match highlight height with selection using line-height */
.editor-container .tiptap mark[data-type='highlight'],
.editor-container .tiptap mark[style*='background'] {
  line-height: 1.5;
  display: inline;
}
</style>

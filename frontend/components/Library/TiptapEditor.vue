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
            class="mx-auto max-w-[932px] px-4 py-6 flex-1 flex flex-col gap-12 print:ml-0 print:max-w-[816px] print:min-w-[816px] relative"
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

  // Only scroll if there's a text selection (not empty)
  if (selection.empty) {
    return
  }

  try {
    // Get the DOM node at the selection start position
    const dom = view.dom
    const startPos = view.domAtPos(selection.from)
    const endPos = view.domAtPos(selection.to)

    // Find the actual text node or element containing the selection
    let targetElement: HTMLElement | null = null

    // Try to get selection from DOM first
    const domSelection = window.getSelection()
    if (domSelection && domSelection.rangeCount > 0) {
      const range = domSelection.getRangeAt(0)

      // Get the common ancestor container
      const container = range.commonAncestorContainer
      if (container.nodeType === Node.TEXT_NODE) {
        targetElement = container.parentElement as HTMLElement
      } else {
        targetElement = container as HTMLElement
      }

      // Try using scrollIntoView on the element (simpler approach)
      if (targetElement) {
        try {
          // Always scroll to ensure bubble menu has space below selection
          const elementRect = targetElement.getBoundingClientRect()
          const containerRect = scrollContainer.value.getBoundingClientRect()

          // Calculate scroll position relative to container
          const elementTopRelative =
            elementRect.top -
            containerRect.top +
            scrollContainer.value.scrollTop
          const elementBottomRelative =
            elementRect.bottom -
            containerRect.top +
            scrollContainer.value.scrollTop

          // Padding for bubble menu (appears below selection)
          const padding = 120
          const containerHeight = containerRect.height
          const currentScrollTop = scrollContainer.value.scrollTop

          // Calculate space below selection in visible area
          const visibleTop = currentScrollTop
          const visibleBottom = currentScrollTop + containerHeight
          const elementBottomInViewport = elementBottomRelative
          const spaceBelow = visibleBottom - elementBottomInViewport

          // Calculate optimal scroll position to show selection with menu space
          let targetScrollTop = currentScrollTop

          // If there's not enough space below for the menu, scroll to make room
          if (spaceBelow < padding) {
            // Scroll so that selection bottom + padding fits in container
            targetScrollTop = elementBottomRelative - containerHeight + padding
          }
          // If selection is too high, scroll to show it better
          else if (elementTopRelative - currentScrollTop < 50) {
            targetScrollTop = elementTopRelative - 50
          } else {
            // Selection is visible, but let's ensure optimal positioning for menu
            // Position selection in upper-middle area to leave room below
            const idealPosition = elementTopRelative - containerHeight * 0.25
            if (Math.abs(currentScrollTop - idealPosition) > 30) {
              targetScrollTop = idealPosition
            } else {
              // Force a small scroll to ensure menu visibility
              targetScrollTop = elementTopRelative - containerHeight * 0.2
            }
          }

          // Ensure scroll position is valid
          targetScrollTop = Math.max(
            0,
            Math.min(
              targetScrollTop,
              scrollContainer.value.scrollHeight - containerHeight
            )
          )

          // Only scroll if there's a meaningful difference (at least 10px)
          const scrollDifference = Math.abs(targetScrollTop - currentScrollTop)
          if (scrollDifference > 10) {
            scrollContainer.value.scrollTo({
              top: targetScrollTop,
              behavior: 'smooth'
            })
          } else {
            // Even if difference is small, try a minimal scroll to ensure visibility
            scrollContainer.value.scrollTo({
              top: targetScrollTop,
              behavior: 'auto' // Use instant scroll for small adjustments
            })
          }
          return
        } catch (e) {
          // Fall through to manual calculation
        }
      }
    }

    // Fallback: use the node from the editor's DOM position
    if (!targetElement) {
      if (startPos.node) {
        targetElement =
          startPos.node.nodeType === Node.TEXT_NODE
            ? (startPos.node.parentElement as HTMLElement)
            : (startPos.node as HTMLElement)
      }
    }

    // If we still don't have a target, try to find the ProseMirror element
    if (!targetElement) {
      const proseMirror = dom.querySelector('.ProseMirror')
      if (proseMirror) {
        targetElement = proseMirror as HTMLElement
      }
    }

    if (!targetElement) {
      return
    }

    // Get the selection's bounding rect relative to viewport
    const selectionRect = targetElement.getBoundingClientRect()
    const containerRect = scrollContainer.value.getBoundingClientRect()

    // Calculate the position relative to the scroll container
    const selectionTopRelative =
      selectionRect.top - containerRect.top + scrollContainer.value.scrollTop
    const selectionBottomRelative =
      selectionRect.bottom - containerRect.top + scrollContainer.value.scrollTop

    // Add padding for the bubble menu (appears below selection)
    const padding = 120 // Space for bubble menu + margin
    const containerHeight = containerRect.height
    const currentScrollTop = scrollContainer.value.scrollTop
    const visibleTop = currentScrollTop
    const visibleBottom = currentScrollTop + containerHeight

    // Calculate desired scroll position
    let targetScrollTop = currentScrollTop

    // If selection is above visible area (with padding)
    if (selectionTopRelative < visibleTop + padding) {
      targetScrollTop = selectionTopRelative - padding
    }
    // If selection is below visible area (with padding)
    else if (selectionBottomRelative > visibleBottom - padding) {
      targetScrollTop = selectionBottomRelative - containerHeight + padding
    } else {
      return
    }

    // Ensure scroll position is valid
    targetScrollTop = Math.max(
      0,
      Math.min(
        targetScrollTop,
        scrollContainer.value.scrollHeight - containerHeight
      )
    )

    // Perform the scroll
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
  background-color: #eff6ff;
  color: inherit;
}

.editor-container .tiptap ::-moz-selection {
  background-color: #eff6ff;
  color: inherit;
}

/* Match highlight height with selection using line-height */
.editor-container .tiptap mark[data-type='highlight'],
.editor-container .tiptap mark[style*='background'] {
  line-height: 1.5;
  display: inline;
}
</style>

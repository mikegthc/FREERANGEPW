<template>
  <BubbleMenu
    v-if="editor"
    :editor="editor"
    plugin-key="oneBubble"
    :tippy-options="tippyOpts"
    :should-show="({ state }) => !state.selection.empty">
    <!-- Panel 1 (top) -->
    <div
      v-if="!showSecondMenu"
      class="bg-white shadow-lg border rounded-lg p-2 flex gap-2">
      <button
        :class="{ 'font-bold text-blue-600': editor.isActive('bold') }"
        @click="editor.chain().focus().toggleBold().run()">
        Bold
      </button>

      <button
        :class="{ 'italic text-blue-600': editor.isActive('italic') }"
        @click="editor.chain().focus().toggleItalic().run()">
        Italic
      </button>

      <button
        class="text-gray-600"
        @click="openSecondMenu">
        More ▾
      </button>
    </div>

    <!-- Panel 2 (bottom) -->
    <div
      v-else
      class="bg-white shadow-lg border rounded-lg p-2 flex gap-2">
      <button
        @click="
          () => {
            editor.chain().focus().setParagraph().run()
            closeSecondMenu()
          }
        ">
        Paragraph
      </button>
      <button
        @click="
          () => {
            editor.chain().focus().toggleHeading({ level: 2 }).run()
            closeSecondMenu()
          }
        ">
        H2
      </button>
      <button
        class="text-red-500"
        @click="closeSecondMenu()">
        ⬅ Back
      </button>
    </div>
  </BubbleMenu>
</template>

<script lang="ts" setup>
import { ref } from 'vue'
import { Editor, EditorContent, BubbleMenu, posToDOMRect } from '@tiptap/vue-3'

const { editor } = defineProps<{ editor: Editor }>()
const showSecondMenu = ref(false)
const editorWidth = ref(0)
const editorLeft = ref(0)

const getEditorRect = () => {
  const dom = editor.view.dom as HTMLElement
  const rect = dom.getBoundingClientRect()
  editorWidth.value = rect.width
  editorLeft.value = rect.left
  return rect
}

// tippy options
const tippyOpts = computed(() => ({
  placement: showSecondMenu.value ? 'bottom' : 'top',
  offset: [0, 10],
  getReferenceClientRect: showSecondMenu.value
    ? () => {
        const selection = window.getSelection()
        if (selection && selection.rangeCount > 0) {
          const rangeRect = selection.getRangeAt(0).getBoundingClientRect()
          // Return a rect at the bottom of the selection
          return {
            top: rangeRect.bottom,
            bottom: rangeRect.bottom,
            left: rangeRect.left,
            right: rangeRect.right,
            width: rangeRect.width,
            height: rangeRect.height
          }
        }
        return getEditorRect() // fallback
      }
    : undefined,
  popperOptions: {
    modifiers: [{ name: 'flip', options: { fallbackPlacements: [] } }]
  }
}))

watch(showSecondMenu, () => {
  const plugin = editor.view.pluginViews.find((p: any) => p.update && p.tippy)
  if (plugin?.tippy) {
    plugin.tippy.setProps(tippyOpts.value)
    plugin.tippy.popperInstance?.update()
  }
})

const openSecondMenu = () => {
  showSecondMenu.value = true
}
const closeSecondMenu = () => {
  showSecondMenu.value = false
}

editor.on('selectionUpdate', ({ editor }) => {
  if (editor.state.selection.empty) {
    showSecondMenu.value = false
  }
})
</script>

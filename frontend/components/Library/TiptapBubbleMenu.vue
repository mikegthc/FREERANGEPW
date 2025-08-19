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
      class="flex h-10 p-0.5 items-center rounded bg-white shadow-md">
      <button
        class="flex p-2 h-9 justify-center items-center gap-2 rounded text-purple-600 hover:opacity-80"
        @click="openSecondMenu">
        <LucideSparkles
          :size="16"
          :stroke-width="1" />
        Ask AI
      </button>
      <button
        class="flex p-2 h-9 justify-center items-center gap-2 rounded text-purple-600 hover:opacity-80"
        @click="editor.chain().focus().setParagraph().run()">
        Test
      </button>
      <!-- P-h Selector -->
      <Select
        v-model="phSelectCurrentType"
        @update:model-value="applyPHSelect()">
        <SelectTrigger>
          <SelectValue placeholder="Select heading" />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="p">Text</SelectItem>
          <SelectItem value="h1">Heading 1</SelectItem>
          <SelectItem value="h2">Heading 2</SelectItem>
          <SelectItem value="h3">Heading 3</SelectItem>
          <SelectItem value="h4">Heading 4</SelectItem>
        </SelectContent>
      </Select>

      <!-- Toggles -->

      <Toggle
        v-model="isSelectionBold"
        @click="editor.chain().focus().toggleBold().run()">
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
import { Editor, EditorContent, posToDOMRect } from '@tiptap/vue-3'
import { BubbleMenu } from '@tiptap/vue-3/menus'
import {
  LucideBold,
  LucideItalic,
  LucideLink,
  LucideList,
  LucideListOrdered,
  LucideSparkles,
  LucideUnderline
} from 'lucide-vue-next'

const { editor } = defineProps<{ editor: Editor }>()

/* P-H Select */
const phSelectCurrentType = ref('p')
const isSelectionBold = ref(false)
const isSelectionItalic = ref(false)
const isSelectionUnderline = ref(false)
const isSelectionList = ref(false)
const isSelectionOrderedList = ref(false)
const isSelectionLink = ref(false)

const applyPHSelect = () => {
  if (!editor) return
  if (phSelectCurrentType.value === 'p') {
    editor.chain().focus().setParagraph().run()
  } else {
    const level = parseInt(phSelectCurrentType.value.replace('h', ''))
    editor.chain().focus().toggleHeading({ level }).run()
  }
}

watch(
  () => editor?.state.selection,
  () => {
    if (!editor) return
    const { $from, $to } = editor.state.selection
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

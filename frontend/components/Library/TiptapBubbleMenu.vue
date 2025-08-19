<template>
  <BubbleMenu
    v-if="editor"
    :editor="editor"
    plugin-key="oneBubble"
    :options="floatingOpts"
    :key="showSecondMenu ? 'second' : 'first'"
    :should-show="({ state }) => !state.selection.empty">
    <!-- Panel 1 (top) -->
    <div
      v-if="!showSecondMenu"
      class="flex h-10 p-0.5 items-center rounded bg-white shadow-md">
      <button
        class="flex flex-1 p-2 min-w-24 h-9 justify-center items-center gap-2 rounded text-purple-600 hover:opacity-80"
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

const calcEditorRect = () => {
  const dom = editor.view.dom as HTMLElement
  const { width, left } = dom.getBoundingClientRect()
  editorWidth.value = width
  editorLeft.value = left
}

// floating options
const floatingOpts = computed(() => ({
  placement: showSecondMenu.value ? 'bottom-start' : 'top',
  middleware: [
    // ensure no flipping unless explicitly needed
    { name: 'flip', options: { fallbackPlacements: [] } },
    { name: 'offset', options: { mainAxis: 10 } }
  ],
  getReferenceClientRect: showSecondMenu.value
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

watch(showSecondMenu, async () => {
  // ensure editorWidth & editorLeft are accurate
  await nextTick()
  calcEditorRect()
  // force Floating UI to recalc position
  const plugin = editor.view.pluginViews.find((p: any) => p.update && p.element)
  plugin?.update(editor.view, null)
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

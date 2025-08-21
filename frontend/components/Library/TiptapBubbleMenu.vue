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

      <Button @click="getSelectedNode">Test</Button>
    </div>

    <!-- Panel 2 (bottom) -->
    <div
      v-else
      class="">
      <AIBubbleMenu :replaceText="replaceText" />
    </div>
  </BubbleMenu>
</template>

<script lang="ts" setup>
import { ref } from 'vue'
import { Editor, EditorContent, posToDOMRect } from '@tiptap/vue-3'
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

interface PHItem {
  value: string
  label: string
  icon: LucideIcon
}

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

const replaceText = (text: string) => {
  console.log(text)
}

const getSelectedNode = () => {
  const { state } = editor
  const { selection } = state
  const { $from } = selection // $from is a ResolvedPos

  // Walk up the node tree until we reach a top-level block node
  for (let depth = $from.depth; depth > 0; depth--) {
    const node = $from.node(depth)
    // Check if it's a block node (paragraph, heading, blockquote, etc.)
    if (node.isBlock) {
      console.log('nod', node)
      return node
    }
  }

  console.log('state', state.doc)
  // fallback: return the root doc node
  return state.doc
}
</script>

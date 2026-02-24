<template>
  <div
    class="w-60 color-bg color-border border flex flex-col rounded-md relative shadow-xl text-sm p-1"
    :style="style()">
    <button
      @click="
        runAtCell(
          () =>
            (editor.chain().focus(undefined, { scrollIntoView: false }) as any)
              .moveColumnRelative('left')
              .run(),
          true
        )
      "
      class="flex p-1.5 items-center gap-2 self-stretch hover:bg-accent cursor-pointer">
      <LucideChevronLeftSquare class="w-4 h-4" />
      Move column left
    </button>
    <button
      @click="
        runAtCell(
          () =>
            (editor.chain().focus(undefined, { scrollIntoView: false }) as any)
              .moveColumnRelative('right')
              .run(),
          true
        )
      "
      class="flex items-center justify-start w-full p-2 gap-2 hover:bg-accent cursor-pointer">
      <LucideChevronRightSquare class="w-4 h-4" />
      Move column right
    </button>
    <button
      @click="
        runAtCell(
          () =>
            editor
              .chain()
              .focus(undefined, { scrollIntoView: false })
              .addColumnBefore()
              .run(),
          true
        )
      "
      class="flex items-center justify-start w-full p-2 gap-2 hover:bg-accent cursor-pointer">
      <LucideArrowLeft class="w-4 h-4" />
      Insert column left
    </button>
    <button
      @click="
        runAtCell(
          () =>
            editor
              .chain()
              .focus(undefined, { scrollIntoView: false })
              .addColumnAfter()
              .run(),
          true
        )
      "
      class="flex items-center justify-start w-full p-2 gap-2 hover:bg-accent cursor-pointer">
      <LucideArrowRight class="w-4 h-4" />
      Insert column right
    </button>
    <button
      @click="
        runAtCell(() =>
          editor
            .chain()
            .focus(undefined, { scrollIntoView: false })
            .deleteColumn()
            .run()
        )
      "
      class="flex items-center justify-start w-full p-2 gap-2 hover:bg-accent cursor-pointer">
      <LucideTrash class="w-4 h-4" />
      Delete column
    </button>
    <button
      @click="
        runAtCell(() =>
          editor
            .chain()
            .focus(undefined, { scrollIntoView: false })
            .deleteTable()
            .run()
        )
      "
      class="flex items-center justify-start w-full p-2 gap-2 hover:bg-accent cursor-pointer">
      <LucideTrash2 class="w-4 h-4" />
      Delete table
    </button>
  </div>
</template>

<script setup lang="ts">
import { nextTick } from 'vue'
import type { Editor } from '@tiptap/core'
import {
  LucideArrowLeft,
  LucideArrowRight,
  LucideChevronRightSquare,
  LucideChevronLeftSquare,
  LucideTrash,
  LucideTrash2
} from 'lucide-vue-next'

const props = defineProps<{
  editor: Editor
  rect: DOMRect
  /** ProseMirror position inside the target cell so row commands apply to that row */
  cellPos: number
}>()

const emit = defineEmits<{ close: [] }>()

// Match TableMenu.vue trigger position so dropdown sits below the button
const TRIGGER_SIZE = 24
const TRIGGER_OFFSET = -8
const DROPDOWN_GAP = 4

function style() {
  const r = props.rect
  const triggerLeft = r.left + r.width / 2 - TRIGGER_SIZE / 2
  const triggerBottom = r.top - TRIGGER_OFFSET
  return {
    position: 'fixed' as const,
    top: `${triggerBottom + DROPDOWN_GAP}px`,
    left: `${triggerLeft}px`,
    transform: 'translateX(0)'
  }
}

/** Fill empty table cells (content.size === 0) with a paragraph so they are editable */
function fillEmptyTableCells(editor: Editor) {
  const { state, view } = editor
  const { selection } = state
  const { $from } = selection
  let tablePos: number | null = null
  let table: ReturnType<typeof $from.node> | null = null
  for (let d = $from.depth; d >= 0; d--) {
    const node = $from.node(d)
    if (node.type.name === 'table') {
      table = node
      tablePos = d > 0 ? $from.before(d) : 0
      break
    }
  }
  if (!table || tablePos === null) return
  const schema = state.schema
  const replacements: {
    from: number
    to: number
    node: any
  }[] = []
  table.descendants((node, pos) => {
    if (node.type.name === 'tableCell' && node.content.size === 0) {
      const from = tablePos! + pos
      replacements.push({
        from,
        to: from + node.nodeSize,
        node: schema.nodes.tableCell!.create(
          node.attrs,
          schema.nodes.paragraph!.create()
        )
      })
    }
  })
  if (replacements.length === 0) return
  const tr = state.tr
  for (let i = replacements.length - 1; i >= 0; i--) {
    const { from, to, node } = replacements[i]!
    tr.replaceWith(from, to, node)
  }
  view.dispatch(tr)
}

function runAtCell(fn: () => void, fillEmptyCells = false) {
  emit('close')
  nextTick(() => {
    props.editor
      .chain()
      .setTextSelection({ from: props.cellPos, to: props.cellPos })
      .focus(undefined, { scrollIntoView: false })
      .run()
    fn()
    if (fillEmptyCells) fillEmptyTableCells(props.editor)
  })
}
</script>

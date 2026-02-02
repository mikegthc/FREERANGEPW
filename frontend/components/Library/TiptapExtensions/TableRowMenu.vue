<script setup lang="ts">
import type { Editor } from '@tiptap/core'
import { LucideArrowDown, LucideArrowUp, LucideTrash } from 'lucide-vue-next';

const props = defineProps<{
    editor: Editor
    rect: DOMRect
    /** ProseMirror position inside the target cell so column commands apply to that column */
    cellPos: number
}>()

const emit = defineEmits<{ close: [] }>()

// Match TableMenu.vue trigger position so dropdown sits below the button
const TRIGGER_SIZE = 24
const TRIGGER_OFFSET = -8
const DROPDOWN_GAP = 4

function style() {
    const r = props.rect
    const triggerLeft = r.left - TRIGGER_SIZE - TRIGGER_OFFSET
    const triggerBottom = r.top + r.height / 2 + TRIGGER_SIZE / 2
    return {
        position: 'fixed' as const,
        top: `${triggerBottom + DROPDOWN_GAP}px`,
        left: `${triggerLeft}px`,
        transform: 'translateX(0)',
    }
}

function runAtCell(fn: () => void) {
    props.editor.chain().focus().setTextSelection({ from: props.cellPos, to: props.cellPos }).run()
    fn()
    emit('close')
}
</script>

<template>
    <div class="absolute flex flex-col w-80  bg-white border rounded-md shadow-xl z-50 items-start" :style="style()">
        <button @click="runAtCell(() => editor.chain().focus().addRowBefore().run())"
            class="flex items-center justify-start w-full p-2 gap-2">
            <LucideArrowUp class="w-4 h-4" />
            Insert row above
        </button>
        <button @click="runAtCell(() => editor.chain().focus().addRowAfter().run())"
            class="flex items-center justify-start w-full p-2 gap-2">
            <LucideArrowDown class="w-4 h-4" />
            Insert row below
        </button>
        <button @click="runAtCell(() => editor.chain().focus().addRowAfter().run())"
            class="flex items-center justify-start w-full p-2 gap-2">
            <LucideTrash class="w-4 h-4" />
            Delete row
        </button>
    </div>
</template>

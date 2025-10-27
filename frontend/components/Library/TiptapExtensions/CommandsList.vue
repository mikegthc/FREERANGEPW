<template>
  <div
    class="flex flex-col p-1 items-start relative rounded-sm border bg-white shadow-md w-60">
    <div class="text-zinc-500 text-xs p-2 hidden">Use AI to do more</div>
    <nav class="flex flex-col text-sm">
      <button
        class="flex p-1.5 items-center gap-2 self-stretch"
        type="button"
        @click="selectItem('ask-ai')">
        <LucideSparkles
          :size="16"
          class="color-icon-magic" />
        Ask AI
      </button>
      <button
        class="flex p-1.5 items-center gap-2 self-stretch"
        type="button"
        @click="selectItem('continue-writing')">
        <LucidePlay
          :size="16"
          class="color-icon-interactive" />
        Rewrite
      </button>
    </nav>
    <div class="text-zinc-500 text-xs p-2">Basic blocks</div>
    <nav class="flex flex-col text-sm">
      <button
        class="flex p-1.5 items-center gap-2 self-stretch"
        type="button"
        @click="toggleBlock('heading', 1)">
        <LucideHeading1
          :size="16"
          class="color-icon-muted" />
        Heading 1
      </button>
      <button
        class="flex p-1.5 items-center gap-2 self-stretch"
        type="button"
        @click="toggleBlock('heading', 2)">
        <LucideHeading2
          :size="16"
          class="color-icon-muted" />
        Heading 2
      </button>
      <button
        class="flex p-1.5 items-center gap-2 self-stretch"
        type="button"
        @click="toggleBlock('heading', 3)">
        <LucideHeading3
          :size="16"
          class="color-icon-muted" />
        Heading 3
      </button>
      <button
        class="flex p-1.5 items-center gap-2 self-stretch"
        type="button"
        @click="toggleBlock('bullet-list')">
        <LucideList
          :size="16"
          class="color-icon-muted" />
        Bullet List
      </button>
      <button
        class="flex p-1.5 items-center gap-2 self-stretch"
        type="button"
        @click="toggleBlock('ordered-list')">
        <LucideListOrdered
          :size="16"
          class="color-icon-muted" />
        Numbered List
      </button>
    </nav>
  </div>
</template>

<script setup>
import {
  LucideHeading1,
  LucideHeading2,
  LucideHeading3,
  LucideList,
  LucideListOrdered,
  LucidePlay,
  LucideSparkles
} from 'lucide-vue-next'

const props = defineProps({
  editor: {
    type: Object,
    required: true
  }
})

const { editor } = props

const toggleBlock = (type, level = null) => {
  // Get the current suggestion range to delete the "/" trigger
  const { from, to } = editor.state.selection

  // Delete the "/" character by extending the range backwards by 1 character
  const rangeStart = Math.max(0, from - 1)
  const rangeEnd = to

  // Delete the "/" trigger and apply the block format
  const chain = editor
    .chain()
    .focus()
    .deleteRange({ from: rangeStart, to: rangeEnd })

  switch (type) {
    case 'heading':
      chain.toggleHeading({ level }).run()
      break
    case 'ordered-list':
      chain.toggleOrderedList().run()
      break
    case 'bullet-list':
      chain.toggleBulletList().run()
      break
    default:
      chain.run()
  }
}

const selectItem = (action) => {
  // Delete the "/" trigger first
  const { from, to } = editor.state.selection
  const rangeStart = Math.max(0, from - 1)
  const rangeEnd = to

  editor.chain().focus().deleteRange({ from: rangeStart, to: rangeEnd }).run()

  // Handle AI actions
  if (action === 'ask-ai') {
    // Implement AI ask functionality
    console.log('Ask AI clicked')
  } else if (action === 'continue-writing') {
    // Implement continue writing functionality
    console.log('Continue writing clicked')
  }
}
</script>

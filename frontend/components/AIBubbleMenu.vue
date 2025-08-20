<template>
  <div class="space-y-2">
    <div
      class="flex w-[40rem] px-3 py-2 items-center gap-2 rounded-md border border-zinc-200 bg-white">
      <LucideSparkles
        :size="16"
        :stroke-width="2"
        class="shrink-0 w-4 h-4" />
      <Input
        placeholder="Ask AI to edit or generate..."
        class="text-sm h-4 border-none outline-none shadow-none focus:border-none focus:outline-none focus-visible:ring-0"
        ref="inputRef" />
      <Button
        class="flex shrink-0 w-7 h-7 justify-center items-center p-0 rounded-full bg-violet-800"
        :variant="'default'">
        <LucideArrowUp
          :size="16"
          :stroke-width="2"
          class="w-4 h-4" />
      </Button>
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  LucideArrowBigDown,
  LucideArrowBigUp,
  LucideArrowUp,
  LucideSparkles
} from 'lucide-vue-next'

const inputRef = ref<HTMLInputElement>(null)

onMounted(() => {
  setTimeout(() => {
    inputRef.value.focus()
  }, 500)
})
</script>

<template>
  <div
    class="flex p-4 items-center gap-2 self-stretch border-b border-zinc-200">
    <LucideTextSelect class="w-4 h-4" />
    <span class="text-sm font-semibold flex-1">Keywords</span>
    <Button
      :variant="'outline'"
      class="ml-auto text-xs px-2 py-2 h-8 color-text-muted">
      Open Keyword Analysis
    </Button>
    <button
      @click="emit('onClose')"
      class="p-2">
      <LucideX class="w-4 h-4" />
    </button>
  </div>
</template>

<script lang="ts" setup>
import { LucideTextSelect, LucideX } from 'lucide-vue-next'

const emit = defineEmits(['onClose'])
</script>

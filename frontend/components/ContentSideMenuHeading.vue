<template>
  <div
    class="flex p-4 items-center gap-2 self-stretch border-b border-zinc-200">
    <LucideHeading1 class="w-4 h-4" />
    <span class="text-sm font-semibold flex-1">Headlines</span>
    <button
      @click="emit('onClose')"
      class="p-2">
      <LucideX class="w-4 h-4" />
    </button>
  </div>
</template>

<script lang="ts" setup>
import { LucideHeading1, LucideX } from 'lucide-vue-next'

const emit = defineEmits(['onClose'])
</script>

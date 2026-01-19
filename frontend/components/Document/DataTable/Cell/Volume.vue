<template>
  <div v-if="volume !== null && volume !== undefined">{{ volume }}</div>
  <TooltipProvider v-else>
    <Tooltip>
      <TooltipTrigger as-child>
        <button class="flex justify-center w-full cursor-default text-base">
          <LucideMinus :strokeWidth="1" />
        </button>
      </TooltipTrigger>
      <TooltipContent><p>This data is not available.</p></TooltipContent>
    </Tooltip>
  </TooltipProvider>
</template>

<script setup lang="ts">
import { LucideMinus } from 'lucide-vue-next'

const { volume } = defineProps(['volume'])
</script>

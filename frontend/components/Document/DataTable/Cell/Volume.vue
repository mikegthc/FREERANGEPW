<template>
  <div v-if="volume !== null && volume !== undefined">{{ volume }}</div>
  <TooltipProvider v-else>
    <Tooltip>
      <TooltipTrigger as-child>
        <div class="flex justify-center w-full cursor-pointer text-base">
          <LucideMinus
            className="w-4 h-4"
            :strokeWidth="1" />
        </div>
      </TooltipTrigger>
      <TooltipContent><p>This data is not available.</p></TooltipContent>
    </Tooltip>
  </TooltipProvider>
</template>

<script setup lang="ts">
import { LucideMinus } from 'lucide-vue-next'

const { volume } = defineProps(['volume'])
</script>

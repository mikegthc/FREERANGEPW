<template>
  <TooltipProvider v-if="kd !== null && kd !== undefined">
    <Tooltip>
      <TooltipTrigger as-child>
        <div class="flex items-center justify-start gap-1 cursor-help">
          <div
            class="w-2.5 h-2.5 rounded-full"
            :class="getColorClass(kd)"></div>
          <span>{{ kd }}%</span>
        </div>
      </TooltipTrigger>
      <TooltipContent class="w-72 py-2 px-3">
        <p>
          <strong>Keyword Difficulty: {{ kd }}%</strong>
          <br />
          <strong class="text-sm">{{ kdInfo.title }}</strong>
          <br />
          {{ kdInfo.description }}
        </p>
        <TooltipArrow
          class="fill-black"
          :width="8" />
      </TooltipContent>
    </Tooltip>
  </TooltipProvider>

  <TooltipProvider v-else>
    <Tooltip>
      <TooltipTrigger as-child>
        <div class="flex justify-center w-full text-base">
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

const { kd } = defineProps(['kd'])

const getColorClass = (value: number) => {
  if (value >= 85) return 'bg-red-600' // Koyu kırmızı
  if (value >= 70) return 'bg-red-500' // Kırmızı
  if (value >= 50) return 'bg-orange-500' // Turuncu
  if (value >= 30) return 'bg-orange-400' // Açık turuncu
  if (value >= 15) return 'bg-yellow-400' // Koyu sarı
  return 'bg-yellow-300' // Açık sarı
}

// KD değerine göre açıklama
const getKDDescription = (value: number) => {
  if (value >= 85) {
    return {
      title: 'Very Hard',
      description:
        'Extremely competitive keyword. Requires significant effort and authority to rank.'
    }
  } else if (value >= 70) {
    return {
      title: 'Hard',
      description:
        'Highly competitive keyword. Needs strong authority and quality content.'
    }
  } else if (value >= 50) {
    return {
      title: 'Difficult',
      description:
        'Moderately competitive. Requires focused optimization and good authority.'
    }
  } else if (value >= 30) {
    return {
      title: 'Possible',
      description: 'Achievable with proper optimization and content quality.'
    }
  } else if (value >= 15) {
    return {
      title: 'Easy',
      description: 'Lower competition. Good opportunity for quick wins.'
    }
  } else {
    return {
      title: 'Very Easy',
      description: 'Minimal competition. Excellent opportunity for new content.'
    }
  }
}

const kdInfo = getKDDescription(kd)
</script>

<style scoped></style>

<template>
  <TooltipProvider>
    <Tooltip>
      <TooltipTrigger as-child>
        <div class="flex items-center startcenter gap-1 cursor-default">
          <div
            class="w-2.5 h-2.5 rounded-full"
            :class="getColorClass(formattedSimilarity)"></div>
          <span>{{ formattedSimilarity }}%</span>
        </div>
      </TooltipTrigger>
      <TooltipContent class="w-72 py-2 px-3">
        <p>
          <strong>Similarity Score: {{ formattedSimilarity }}%</strong>
          <br />
          <strong class="text-sm">{{ similarityInfo.title }}</strong>
          <br />
          {{ similarityInfo.description }}
        </p>
        <TooltipArrow
          class="fill-black"
          :width="8" />
      </TooltipContent>
    </Tooltip>
  </TooltipProvider>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
  TooltipArrow
} from '~/components/ui/tooltip'

const props = defineProps({
  similarity: {
    type: Number,
    default: 0
  }
})

const formattedSimilarity = computed(() => {
  if (props.similarity === null || props.similarity === undefined) return 0
  return Math.round(props.similarity * 100)
})

const getColorClass = (value: number) => {
  if (value >= 80) return 'bg-green-500' // High similarity - Green
  if (value >= 60) return 'bg-green-400' // Good similarity
  if (value >= 40) return 'bg-amber-400' // Medium similarity - Amber
  if (value >= 20) return 'bg-amber-300' // Low similarity
  return 'bg-red-400' // Very low similarity - Red
}

// Similarity description based on value
const getSimilarityDescription = (value: number) => {
  if (value >= 80) {
    return {
      title: 'Excellent Match',
      description:
        'This keyword is highly relevant to your content and target audience. Strong recommendation to include.'
    }
  } else if (value >= 60) {
    return {
      title: 'Good Match',
      description:
        'This keyword shows strong relevance to your topic and would add value to your content.'
    }
  } else if (value >= 40) {
    return {
      title: 'Moderate Match',
      description:
        'This keyword has some relevance to your topic. Consider including if it fits naturally.'
    }
  } else if (value >= 20) {
    return {
      title: 'Weak Match',
      description:
        'This keyword has limited relevance to your topic. Use only if it serves a specific purpose.'
    }
  } else {
    return {
      title: 'Poor Match',
      description:
        "This keyword has minimal relevance to your content. Not recommended unless there's a strategic reason."
    }
  }
}

const similarityInfo = computed(() =>
  getSimilarityDescription(formattedSimilarity.value)
)
</script>

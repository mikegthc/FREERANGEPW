<template>
  <TooltipProvider>
    <Tooltip>
      <TooltipTrigger as-child>
        <div class="flex items-center justify-center cursor-default">
          <div
            class="w-6 h-6 rounded-full flex items-center justify-center text-xs color-text-onColor"
            :class="getColorClass(scorePercentage)">
            {{ scorePercentage }}
          </div>
        </div>
      </TooltipTrigger>
      <TooltipContent class="w-72 py-2 px-3">
        <p>
          <strong>Score: {{ scorePercentage }}</strong>
          <br />
          <strong class="text-sm">{{ scoreInfo.title }}</strong>
          <br />
          {{ scoreInfo.description }}
        </p>
        <TooltipArrow
          class="fill-black"
          :width="8" />
      </TooltipContent>
    </Tooltip>
  </TooltipProvider>
</template>

<script setup lang="ts">
const { score } = defineProps(['score'])

const scorePercentage = Math.round(score * 100)

const getScoreDescription = (score: number) => {
  if (score >= 85) {
    return {
      title: 'Excellent Opportunity',
      description:
        'High-value keyword with strong potential. Highly recommended for primary content focus and SEO strategy.'
    }
  } else if (score >= 70) {
    return {
      title: 'Strong Candidate',
      description:
        'Very good keyword choice with balanced metrics. Recommended for main content sections.'
    }
  } else if (score >= 50) {
    return {
      title: 'Moderate Potential',
      description:
        'Average performance metrics. Suitable for supporting content and secondary focus.'
    }
  } else if (score >= 30) {
    return {
      title: 'Basic Opportunity',
      description:
        'Limited potential but might work in specific contexts or long-tail strategy.'
    }
  } else if (score >= 15) {
    return {
      title: 'Supplementary Option',
      description:
        'Can be used as supporting keyword in very specific contexts.'
    }
  } else {
    return {
      title: 'Low Potential',
      description:
        'Very limited SEO value. Consider focusing on higher-scoring keywords.'
    }
  }
}

const getColorClass = (value: number) => {
  if (value >= 85) return 'bg-green-900'
  if (value >= 70) return 'bg-green-800'
  if (value >= 50) return 'bg-lime-800'
  if (value >= 30) return 'bg-amber-700'
  if (value >= 15) return 'bg-orange-700'
  return 'bg-red-800'
}

const scoreInfo = getScoreDescription(scorePercentage)
</script>

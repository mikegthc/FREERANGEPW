<template>
  <div class="flex p-4 self-stretch border-b">
    <TooltipProvider>
      <Tooltip>
        <TooltipTrigger as-child>
          <button
            class="flex p-2 flex-col flex-1 items-center justify-center cursor-default">
            <div class="color-text-muted text-xs">Words</div>
            <div class="flex gap-1 font-semibold items-center">
              <LucideCircle
                class="w-3 h-3"
                :class="getWordCountColorClasses(wordCount)" />
              <span>{{ wordCount }}</span>
            </div>
            <span class="hidden text-xs color-text-muted">
              {{ suggestedWordCount }}
            </span>
          </button>
        </TooltipTrigger>
        <TooltipContent>
          <p>Total number of words in the content</p>
          <TooltipArrow
            class="fill-primary"
            :width="8" />
        </TooltipContent>
      </Tooltip>
    </TooltipProvider>
    <TooltipProvider>
      <Tooltip>
        <TooltipTrigger as-child>
          <button
            class="flex p-2 flex-col flex-1 items-center border-l justify-center cursor-default">
            <div class="color-text-muted text-xs">Headers</div>
            <div class="flex gap-1 font-semibold items-center">
              <LucideCircle
                class="w-3 h-3"
                :class="getHeadlineColorClasses(headerCount)" />
              {{ headerCount }}
            </div>
            <span class="hidden text-xs color-text-muted">
              {{ suggestedHeadlineCount }}
            </span>
          </button>
        </TooltipTrigger>
        <TooltipContent>
          <p>Total number of headings in the content</p>
          <TooltipArrow
            class="fill-primary"
            :width="8" />
        </TooltipContent>
      </Tooltip>
    </TooltipProvider>
    <TooltipProvider>
      <Tooltip>
        <TooltipTrigger as-child>
          <button
            class="flex p-2 flex-col flex-1 items-center border-l justify-center cursor-default">
            <div class="color-text-muted text-xs">Links</div>
            <div class="flex gap-1 font-semibold items-center">
              <LucideCircle
                class="w-3 h-3"
                :class="getLinkColorClasses(linkCount)" />
              <span>{{ linkCount }}</span>
            </div>
            <span class="hidden text-xs color-text-muted">
              {{ suggestedLinkCount }}
            </span>
          </button>
        </TooltipTrigger>
        <TooltipContent>
          <p>Total number of internal and external links in the content</p>
          <TooltipArrow
            class="fill-primary"
            :width="8" />
        </TooltipContent>
      </Tooltip>
    </TooltipProvider>
  </div>
</template>

<script setup lang="ts">
import { LucideCircle } from 'lucide-vue-next'
import { storeToRefs } from 'pinia'
import { useSeoStructureStore } from '~/store/seoStructure'

const seoStructureStore = useSeoStructureStore()

// Get all data from store
const {
  wordCount,
  headerCount,
  linkCount,
  suggestedWordCount,
  suggestedHeadlineCount,
  suggestedLinkCount,
  suggestedHeadlineCountMin,
  suggestedHeadlineCountMax,
  suggestedWordCountMin,
  suggestedWordCountMax,
  suggestedExternalLinkMinCount,
  suggestedExternalLinkMaxCount,
  suggestedInternalLinkMinCount,
  suggestedInternalLinkMaxCount
} = storeToRefs(seoStructureStore)

const getWordCountColorClasses = (count: number) => {
  if (
    count >= suggestedWordCountMin.value &&
    count <= suggestedWordCountMax.value
  ) {
    return 'text-emerald-600 fill-emerald-600'
  }
  return 'text-yellow-500 fill-yellow-500'
}

const getHeadlineColorClasses = (count: number) => {
  if (
    count >= suggestedHeadlineCountMin.value &&
    count <= suggestedHeadlineCountMax.value
  ) {
    return 'text-emerald-600 fill-emerald-600'
  }
  return 'text-yellow-500 fill-yellow-500'
}

const getLinkColorClasses = (count: number) => {
  if (
    count >=
      suggestedExternalLinkMinCount.value +
        suggestedInternalLinkMinCount.value &&
    count <=
      suggestedExternalLinkMaxCount.value + suggestedInternalLinkMaxCount.value
  ) {
    return 'text-emerald-600 fill-emerald-600'
  }
  return 'text-yellow-500 fill-yellow-500'
}
</script>

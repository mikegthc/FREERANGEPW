<template>
  <div class="flex p-4 self-stretch border-b">
    <div class="flex p-2 flex-col flex-1 items-center justify-center">
      <div class="color-text-muted text-xs">Words</div>
      <div class="flex gap-1 font-semibold items-center">
        <LucideCircle
          class="w-3 h-3"
          :class="getWordCountColorClasses(wordCount)" />
        <span>{{ wordCount }}</span>
      </div>
      <span class="text-xs color-text-muted">
        {{ suggestedWordCount }}
      </span>
    </div>
    <div class="flex p-2 flex-col flex-1 items-center border-l justify-center">
      <div class="color-text-muted text-xs">Headers</div>
      <div class="flex gap-1 font-semibold items-center">
        <LucideCircle
          class="w-3 h-3"
          :class="getHeadlineColorClasses(headerCount)" />
        {{ headerCount }}
      </div>
      <span class="text-xs color-text-muted">
        {{ suggestedHeadlineCount }}
      </span>
    </div>

    <div class="flex p-2 flex-col flex-1 items-center border-l justify-center">
      <div class="color-text-muted text-xs">Links</div>
      <div class="flex gap-1 font-semibold items-center">
        <LucideCircle
          class="w-3 h-3"
          :class="getLinkColorClasses(linkCount)" />
        <span>{{ linkCount }}</span>
      </div>
      <span class="text-xs color-text-muted">
        {{ suggestedLinkCount }}
      </span>
    </div>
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
  suggestedLinkCount
} = storeToRefs(seoStructureStore)

const getWordCountColorClasses = (count: number) => {
  if (
    count < suggestedWordCount.value * 1.3 &&
    count > suggestedWordCount.value * 0.7
  ) {
    return 'text-emerald-600 fill-emerald-600'
  }
  return 'text-yellow-500 fill-yellow-500'
}

const getHeadlineColorClasses = (count: number) => {
  if (count === suggestedHeadlineCount.value) {
    return 'text-emerald-600 fill-emerald-600'
  }
  return 'text-yellow-500 fill-yellow-500'
}

const getLinkColorClasses = (count: number) => {
  if (count === suggestedLinkCount.value) {
    return 'text-emerald-600 fill-emerald-600'
  }
  return 'text-yellow-500 fill-yellow-500'
}
</script>

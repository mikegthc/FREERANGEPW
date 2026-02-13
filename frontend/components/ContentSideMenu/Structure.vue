<template>
  <div class="flex flex-col h-full">
    <div class="flex p-4 items-center gap-2 self-stretch border-b color-border">
      <LucideTextSelect class="w-4 h-4" />
      <span class="text-sm font-semibold flex-1">Structure</span>
      <button
        @click="emit('onClose')"
        class="p-2"
        aria-label="Close Structure Side Menu">
        <LucideX class="w-4 h-4" />
      </button>
    </div>
    <div class="flex flex-col items-start self-stretch overflow-auto">
      <!-- Number of words, headers, links-->
      <ContentSideMenuStructureNumbers v-if="isIssuesCalculated" />

      <!-- Accordions for title, meta description, headlines, links -->
      <div class="px-4">
        <ContentSideMenuStructureTitle v-if="isIssuesCalculated" />
        <ContentSideMenuStructureMetaDescription v-if="isIssuesCalculated" />
        <ContentSideMenuStructureHeadlines v-if="isIssuesCalculated" />
        <ContentSideMenuStructureWords v-if="isIssuesCalculated" />
        <ContentSideMenuStructureLinks v-if="isIssuesCalculated" />
      </div>
    </div>
  </div>
</template>

<script lang="ts" setup>
import { LucideTextSelect, LucideX } from 'lucide-vue-next'
import { storeToRefs } from 'pinia'
import { useSeoStructureStore } from '~/store/seoStructure'

const emit = defineEmits(['onClose'])

const seoStructureStore = useSeoStructureStore()

// Get calculation status from store
const { isIssuesCalculated } = storeToRefs(seoStructureStore)

onMounted(() => {
  seoStructureStore.initializeCalculations()
  seoStructureStore.calculateIssues()
})
</script>

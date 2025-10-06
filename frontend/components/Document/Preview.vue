<template>
  <div class="flex justify-center self-stretch mt-14">
    <div
      class="ml-0 lg:ml-72 xl:ml-36 2xl:ml-0 max-w-[932px] min-w-[932px] px-4 py-8 flex-1 flex flex-col gap-12 print:ml-0 print:max-w-[816px] print:min-w-[816px]">
      <DocumentOverview
        :data="contentStore.overview"
        :document-id="contentStore.document?.brief_id"
        :mode="mode"
        v-if="contentStore.overview" />
      <DocumentPerformance
        :data="contentStore.performance"
        :document-id="contentStore.document?.brief_id"
        :mode="mode"
        v-if="contentStore.performance" />
      <DocumentAIKeywordAnalysis
        :data="contentStore.keywordsAnalysis"
        :document-id="contentStore.document?.brief_id"
        :mode="mode"
        v-if="contentStore.keywordsAnalysis" />
      <DocumentAICompetitorAnalysis
        :data="contentStore.competitorAnalysis"
        :document-id="contentStore.document?.brief_id"
        :mode="mode"
        v-if="contentStore.competitorAnalysis" />
      <DocumentSEOStructure
        :data="contentStore.seoStructure"
        :document-id="contentStore.document?.brief_id"
        :mode="mode"
        v-if="contentStore.seoStructure" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { useContentStore } from '~/store/content'

const mode = 'preview'

const contentStore = useContentStore()
</script>

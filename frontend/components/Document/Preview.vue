<template>
  <div class="flex justify-center self-stretch mt-14">
    <div
      class="ml-0 lg:ml-72 xl:ml-36 2xl:ml-0 max-w-[932px] min-w-[932px] px-4 py-8 flex-1 flex flex-col gap-12 print:ml-0 print:max-w-[816px] print:min-w-[816px]">
      <DocumentOverview
        :data="contentStore.overview"
        :document-id="documentId"
        :source="'content'"
        :mode="mode"
        :loading="overviewLoading"
        v-if="contentStore.overview" />
      <DocumentPerformance
        :data="contentStore.performance"
        :document-id="documentId"
        :mode="mode"
        :loading="performanceLoading"
        v-if="contentStore.performance" />
      <DocumentAIKeywordAnalysis
        :data="contentStore.keywordsAnalysis"
        :mode="mode"
        :loading="keywordAnalysisLoading"
        v-if="contentStore.keywordsAnalysis" />
      <DocumentAICompetitorAnalysis
        :data="contentStore.competitorAnalysis"
        :document-id="documentId"
        :mode="mode"
        :loading="competitorAnalysisLoading"
        v-if="contentStore.competitorAnalysis" />
      <DocumentSEOStructure
        :data="contentStore.seoStructure"
        :document-id="documentId"
        :mode="mode"
        :loading="seoStructureLoading"
        v-if="contentStore.seoStructure" />
    </div>
  </div>
</template>

<script setup lang="ts">
import DocumentOverview from '~/components/Document/Overview.vue'
import DocumentPerformance from '~/components/Document/Performance.vue'
import DocumentAIKeywordAnalysis from '~/components/Document/AIKeywordAnalysis.vue'
import DocumentAICompetitorAnalysis from '~/components/Document/AICompetitorAnalysis.vue'
import DocumentSEOStructure from '~/components/Document/SEOStructure.vue'
import { useContentStore } from '~/store/content'

const mode = 'preview'

const contentStore = useContentStore()

const documentId = computed(
  () => contentStore.document?.brief_id?.toString() ?? ''
)

const overviewLoading = ref(true)
const performanceLoading = ref(true)
const keywordAnalysisLoading = ref(true)

const competitorAnalysisLoading = ref(true)
const seoStructureLoading = ref(true)

watch(
  () => contentStore.initialLoading,
  (newValue) => {
    if (!newValue) {
      overviewLoading.value = false
      performanceLoading.value = false
      keywordAnalysisLoading.value = false
      competitorAnalysisLoading.value = false
      seoStructureLoading.value = false
    }
  }
)

onMounted(() => {
  if (!contentStore.initialLoading) {
    overviewLoading.value = false
    performanceLoading.value = false
    keywordAnalysisLoading.value = false
    competitorAnalysisLoading.value = false
    seoStructureLoading.value = false
  }
})
</script>

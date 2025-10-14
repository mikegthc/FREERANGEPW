<template>
  <div class="flex flex-col items-start flex-1 self-stretch h-screen">
    <AppHeader>
      <template v-slot:header_left>
        <div class="flex items-center gap-2 max-w-[300px]">
          <NuxtLink
            to="/"
            class="flex w-9 h-9 justify-center items-center rounded-md border border-zinc-200 shadow-sm">
            <LucideArrowLeft class="w-4 h-4" />
          </NuxtLink>
          <NuxtLink
            to="/"
            class="text-xs hover:underline">
            Documents
          </NuxtLink>
          <span class="text-xs">/</span>
          <h1 class="text-xs font-semibold truncate">
            {{
              (documentData as any)?.title ||
              `${documentData?.focus_keyword || 'Document'} (${
                documentData?.language || ''
              })`
            }}
          </h1>
        </div>
      </template>
      <template
        name="header_center"
        v-if="documentData"
        v-slot:header_center>
        <div class="flex justify-center w-full min-w-[300px]">
          <Tabs
            default-value="account"
            v-model="mode">
            <TabsList class="grid w-full grid-cols-2">
              <TabsTrigger
                class="w-32"
                value="edit">
                Edit
              </TabsTrigger>
              <TabsTrigger
                class="w-32"
                value="preview">
                Preview
              </TabsTrigger>
            </TabsList>
          </Tabs>
        </div>
      </template>
      <template
        v-slot:header_right
        name="header_right"
        v-if="documentData">
        <div class="flex gap-2">
          <AppHeaderStatusSwitch :variant="'brief'" />
          <Button
            variant="outline"
            size="sm"
            :disabled="step < 5"
            @click="exportToPDF">
            Export
          </Button>
        </div>
      </template>
    </AppHeader>
    <div class="flex justify-center self-stretch mt-14">
      <div
        class="w-72 px-4 py-8 max-h-[calc(100vh-56px)] fixed left-0 print:hidden"
        :class="{ invisible: mode === 'preview' }">
        <div
          class="color-bg rounded-lg flex-1 shadow-sm-strong hidden lg:block">
          <DocumentSidebar />
        </div>
      </div>
      <div
        class="ml-0 lg:ml-72 xl:ml-36 2xl:ml-0 max-w-[932px] min-w-[932px] px-4 py-8 flex-1 flex flex-col gap-12 print:ml-0 print:max-w-[816px] print:min-w-[816px]">
        <DocumentOverview
          :data="overviewData"
          :document-id="documentID"
          :loading="overviewLoading"
          :mode="mode"
          v-if="!overviewError" />
        <DocumentPerformance
          :data="performanceData"
          :document-id="documentID"
          :loading="performanceLoading"
          :mode="mode"
          v-if="!performanceError" />
        <DocumentAIKeywordAnalysis
          :data="keywordData"
          :document-id="documentID"
          :loading="keywordLoading"
          :mode="mode"
          :scoring="scoringData"
          v-if="!keywordError" />
        <DocumentAICompetitorAnalysis
          :data="competitorData"
          :document-id="documentID"
          :loading="competitorLoading"
          :mode="mode"
          v-if="!competitorError" />
        <SEOStructure
          :data="seoStructureData"
          :document-id="documentID"
          :loading="seoStructureLoading"
          :mode="mode"
          v-if="!seoStructureError" />
      </div>
    </div>
  </div>
</template>

<script lang="ts" setup>
import { useToast } from '~/components/ui/toast'
import { useDocumentStore } from '~/store/document'
import type { DocumentItem } from '~/store/document'
import { LucideArrowLeft, LucideRotateCw } from 'lucide-vue-next'
import { Button } from '~/components/ui/button'
import { SEOStructure } from '~/components/Document'
import type { DocumentMetadata } from '~/types/metadata'
import { useSingleDocumentStore } from '~/store/singleDocument'

const mode = defineModel({ default: 'edit' })

const route = useRoute()
const documentID = <string>route.params.id

const { toast } = useToast()

const step = ref(0)

const {
  getDocument,
  getDocumentOverview,
  getDocumentPerformance,
  getDocumentKeywordAnalysis,
  getDocumentMetadata,
  getDocumentCompetitorAnalysis,
  getDocumentSEOStructure,
  reprocessDocument: storeReprocessDocument
} = useDocumentStore()

const { setDocument } = useSingleDocumentStore()

const documentData = ref<DocumentItem | null>(null)

provide('documentData', documentData)

let documentMetadata = null
let scoringData = {
  defaults: null,
  weights: null
}

const overviewData = ref<null | DocumentOverview>(null)
const performanceData = ref(null)
const keywordData = ref<DocumentKeywordAnalysis | null>(null)
const competitorData = ref(null)
const seoStructureData = ref(null)

const overviewLoading = ref(true)
const performanceLoading = ref(true)
const keywordLoading = ref(true)
const competitorLoading = ref(true)
const seoStructureLoading = ref(true)

const overviewError = ref(false)
const performanceError = ref(false)
const keywordError = ref(false)
const competitorError = ref(false)
const seoStructureError = ref(false)

const keywordNumber1 = ref(false)

let lastScrollTop = 0
let scrollCancel = ref(false)

onMounted(async () => {
  window.addEventListener('scroll', handleScroll)

  try {
    documentData.value = await getDocument(documentID)
    if (!documentData.value) {
      console.error('[DEBUG] Failed to load document data')
      return
    }

    setDocument(documentData.value)

    const documentMetadataResponse = await getDocumentMetadata(documentID)
    documentMetadata = documentMetadataResponse.data
    scoringData = {
      defaults: documentMetadata.default_keyword_scoring_weights,
      weights:
        documentMetadata.keyword_scoring_weights ??
        documentMetadata.default_keyword_scoring_weights
    }

    const overviewResponse = await getDocumentOverview(documentID)
    overviewData.value = overviewResponse.data
    overviewError.value = overviewResponse.error
    sectionContentLoaded()
    overviewLoading.value = false

    const performanceResponse = await getDocumentPerformance(documentID)
    performanceData.value = performanceResponse.data
    performanceError.value = performanceResponse.error
    sectionContentLoaded()
    performanceLoading.value = false

    const keywordResponse = await getDocumentKeywordAnalysis(documentID)

    keywordData.value = { ...keywordResponse.data, scoring: scoringData }
    keywordError.value = keywordResponse.error
    sectionContentLoaded()
    keywordLoading.value = false

    const competitorResponse = await getDocumentCompetitorAnalysis(documentID)
    competitorData.value = competitorResponse.data
    competitorError.value = competitorResponse.error
    sectionContentLoaded()
    competitorLoading.value = false

    const seoStructureResponse = await getDocumentSEOStructure(documentID)
    seoStructureData.value = seoStructureResponse.data
    seoStructureError.value = seoStructureResponse.error
    sectionContentLoaded()
    seoStructureLoading.value = false
  } catch (error) {
    console.error('[DEBUG] Error loading document:', error)
  }
})

watch(overviewData, async (newValue, oldValue) => {
  if (newValue && newValue.ranking === 50) {
    toast({
      description: `[${documentData.value?.focus_keyword}] is currently not in the top 50 search results in [${documentData.value?.language}] for [${documentData.value?.country}].`,
      variant: 'default'
    })
  }
})

const handleScroll = () => {
  let st = document.documentElement.scrollTop

  if (step.value > 0) {
    if (st < lastScrollTop) {
      scrollCancel.value = true
    }
    lastScrollTop = st
  }
}

const sectionContentLoaded = () => {
  step.value++
  if (!scrollCancel.value) {
    // setTimeout(() => {
    //   window.scroll({ top: document.body.scrollHeight, behavior: 'smooth' })
    // }, 200)
  }
}

const exportToPDF = () => {
  mode.value = 'preview'
  setTimeout(() => {
    window.print()
  }, 1000)
}

const reprocessDocument = async () => {
  try {
    const success = await storeReprocessDocument(documentID)
    if (success) {
      toast({
        title: 'Processing Started',
        description: 'Document reprocessing has been initiated'
      })
    } else {
      throw new Error('Failed to reprocess document')
    }
  } catch (error) {
    console.error('[DEBUG] Error reprocessing document:', error)
    toast({
      title: 'Error',
      description: 'Failed to reprocess document',
      variant: 'destructive'
    })
  }
}
</script>

<style></style>

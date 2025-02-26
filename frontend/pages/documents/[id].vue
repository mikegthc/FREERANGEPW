<template>
  <div class="flex justify-center">
    <div
      class="w-72 px-4 py-8 max-h-[calc(100vh-56px)] fixed left-0 print:hidden"
      :class="{ invisible: mode === 'preview' }">
      <div class="color-bg rounded-lg flex-1 shadow-sm-strong hidden lg:block">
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
        v-if="!keywordError" />
      <DocumentAICompetitorAnalysis
        :data="competitorData"
        :document-id="documentID"
        :loading="competitorLoading"
        :mode="mode"
        v-if="!competitorError" />
      <DocumentAIContentAnalysis
        :mode="mode"
        :data="contentData"
        v-if="contentData !== null && !contentError" />
      <DocumentAISEOStructure
        :data="seoStructureData"
        :loading="seoStructureLoading"
        :mode="mode"
        v-if="!seoStructureError" />
    </div>
  </div>
  <Teleport
    to="#header_left"
    v-if="documentData">
    <div class="flex items-center gap-2 max-w-[300px]">
      <NuxtLink
        to="/"
        class="text-xs hover:underline">
        Documents
      </NuxtLink>
      <span class="text-xs">/</span>
      <h1 class="text-xs font-semibold truncate">
        {{
          (documentData as any)?.title || 
          `${documentData?.keyword || 'Document'} (${documentData?.language || ''})`
        }}
      </h1>
    </div>
  </Teleport>
  <Teleport
    to="#header_center"
    v-if="documentData">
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
  </Teleport>
  <Teleport
    v-if="documentData"
    to="#header_right">
    <div class="flex">
      <Button
        variant="outline"
        size="sm"
        :disabled="step < 5"
        @click="exportToPDF">
        Export
      </Button>
      <Button
        variant="outline" 
        size="sm"
        class="ml-2"
        @click="reprocessDocument">
        <LucideRotateCw class="mr-2 h-4 w-4" />
        Reprocess
      </Button>
    </div>
  </Teleport>
  <ProcessManager ref="processManager" :document-id="documentID" />
  
  <!-- Debug button to test ProcessManager -->
  <div class="fixed bottom-4 right-4 z-50">
    <Button @click="testProcessManager" variant="outline" size="sm">
      Test Processing UI
    </Button>
  </div>
</template>

<script lang="ts" setup>
import { useToast } from '~/components/ui/toast'
import { useDocumentStore } from '~/store/document'
import type { DocumentItem } from '~/store/document'
import { LucideRotateCw } from 'lucide-vue-next'
import { Button } from '~/components/ui/button'
import ProcessManager from '~/components/Document/ProcessManager.vue'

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
  getDocumentCompetitorAnalysis,
  getDocumentContentAnalysis,
  getDocumentSEOStructure
} = useDocumentStore()

const documentData = ref<DocumentItem | null>(null)

const overviewData = ref<null | DocumentOverview>(null)
const performanceData = ref(null)
const keywordData = ref<DocumentKeywordAnalysis | null>(null)
const competitorData = ref(null)
const contentData = ref(null)
const seoStructureData = ref(null)

const overviewLoading = ref(true)
const performanceLoading = ref(true)
const keywordLoading = ref(true)
const competitorLoading = ref(true)
const contentLoading = ref(true)
const seoStructureLoading = ref(true)

const overviewError = ref(false)
const performanceError = ref(false)
const keywordError = ref(false)
const competitorError = ref(false)
const contentError = ref(false)
const seoStructureError = ref(false)

const keywordNumber1 = ref(false)

let lastScrollTop = 0
let scrollCancel = ref(false)

const processManager = ref<InstanceType<typeof ProcessManager> | null>(null)

onMounted(async () => {
  window.addEventListener('scroll', handleScroll)
  console.log('[DEBUG] Document page mounted, processManager:', processManager.value)
  
  try {
    documentData.value = await getDocument(documentID)
    console.log('[DEBUG] Document data:', documentData.value)
    if (!documentData.value) {
      console.error('[DEBUG] Failed to load document data')
      return
    }

    // Check if document is in processing state and show the processing UI
    if (documentData.value && 
        (documentData.value as any).status === 'processing' && 
        processManager.value) {
      console.log('[DEBUG] Document is in processing state, showing processing UI')
      processManager.value.trackDocumentProcessing(documentID)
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
    keywordData.value = keywordResponse.data
    keywordError.value = keywordResponse.error
    sectionContentLoaded()
    keywordLoading.value = false
    const competitorResponse = await getDocumentCompetitorAnalysis(documentID)
    competitorData.value = competitorResponse.data
    competitorError.value = competitorResponse.error
    sectionContentLoaded()
    competitorLoading.value = false
    const contentResponse = await getDocumentContentAnalysis(documentID)
    contentData.value = contentResponse.data
    contentError.value = contentResponse.error
    sectionContentLoaded()
    contentLoading.value = false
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
      description: `[${documentData.value?.keyword}] is currently not in the top 50 search results in [${documentData.value?.language}] for [${documentData.value?.country}].`,
      variant: 'default'
    })
  }
})

watch(keywordData, async (newValue, oldValue) => {
  if (newValue && newValue.keyword_number_1 === true) {
    toast({
      title: `[${documentData.value?.keyword}] is already at the top rank- #1`,
      description: 'No keyword or competitor analysis will be generated.',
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
    // Create a new store instance to get the reprocessDocument method directly
    const documentStoreInstance = useDocumentStore()
    if (processManager.value) {
      const success = await documentStoreInstance.reprocessDocument(documentID)
      if (success && processManager.value) {
        processManager.value.trackDocumentProcessing(documentID)
      }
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

// Test function to manually trigger the ProcessManager
const testProcessManager = () => {
  if (processManager.value) {
    toast({
      title: 'Testing ProcessManager',
      description: 'Showing processing UI'
    })
    processManager.value.showProcessingOverlay(true)
  } else {
    toast({
      title: 'Error',
      description: 'ProcessManager not initialized',
      variant: 'destructive'
    })
  }
}
</script>

<style></style>

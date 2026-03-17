<template>
  <div
    class="flex flex-col items-start flex-1 self-stretch min-h-screen w-full max-w-full overflow-x-hidden">
    <AppHeader>
      <!-- Mobile Navigation Menu Button -->
      <template v-slot:header_mobile_menu>
        <Sheet v-model:open="isMobileSidebarOpen">
          <SheetTrigger as-child>
            <Button
              variant="ghost"
              size="icon"
              class="lg:hidden w-[42px] h-[42px] color-bg rounded-lg border mr-2"
              aria-label="Open navigation menu">
              <LucideMenu
                :stroke-width="1"
                :size="18" />
            </Button>
          </SheetTrigger>
          <SheetContent
            side="left"
            class="w-72 p-0"
            aria-describedby="mobile-nav-description">
            <SheetHeader class="p-4 border-b">
              <SheetTitle class="sr-only">Navigation Menu</SheetTitle>
              <p
                id="mobile-nav-description"
                class="sr-only">
                Document navigation and actions
              </p>
              <NuxtLink
                to="/"
                class="flex items-center gap-2 text-sm font-medium hover:text-primary transition-colors"
                @click="isMobileSidebarOpen = false">
                <LucideArrowLeft
                  class="w-4 h-4"
                  aria-hidden="true" />
                Back to Documents
              </NuxtLink>
            </SheetHeader>
            <div class="overflow-y-auto h-[calc(100%-60px)]">
              <DocumentSidebar @navigate="isMobileSidebarOpen = false" />
            </div>
          </SheetContent>
        </Sheet>
      </template>

      <template v-slot:header_left>
        <div class="flex items-center gap-2 max-w-[300px] min-w-0">
          <!-- Back button - hidden on mobile (shown in hamburger menu) -->
          <NuxtLink
            to="/"
            class="hidden lg:flex w-9 h-9 justify-center items-center rounded-md shadow-sm hover:bg-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
            aria-label="Back to documents list">
            <LucideArrowLeft
              class="w-4 h-4"
              aria-hidden="true" />
          </NuxtLink>
          <div class="flex flex-col gap-0.5 overflow-hidden min-w-0">
            <div class="flex items-center gap-1 sm:gap-2 overflow-hidden">
              <span
                class="text-xs text-muted-foreground shrink-0 hidden sm:inline">
                #SB-{{ documentData?.id }}
              </span>
              <h1
                class="text-xs font-medium whitespace-nowrap overflow-hidden text-ellipsis"
                :title="documentData?.title">
                {{ documentData?.title }}
              </h1>
              <div
                class="text-[10px] font-medium bg-accent px-1 rounded-full text-muted-foreground shrink-0 hidden sm:block">
                <TooltipProvider v-if="documentData?.language">
                  <Tooltip>
                    <TooltipTrigger as-child>
                      <button
                        class="cursor-help"
                        :aria-label="`Language: ${languages[documentData?.language]}`">
                        {{ documentData?.language }}
                      </button>
                    </TooltipTrigger>

                    <TooltipContent>
                      <p>
                        {{ languages[documentData?.language] }}
                      </p>
                    </TooltipContent>
                  </Tooltip>
                </TooltipProvider>
              </div>
              <div
                class="rounded-full overflow-hidden shrink-0 opacity-50 w-3.5 h-3.5 hidden sm:block">
                <TooltipProvider v-if="documentData?.country">
                  <Tooltip>
                    <TooltipTrigger as-child>
                      <button
                        class="cursor-help w-3.5 h-3.5"
                        :aria-label="`Country: ${countries[documentData?.country?.toLowerCase()]}`">
                        <span
                          style="width: 16px; height: 16px"
                          :class="`overflow-hidden h-4 rounded-full fi fis fi-${(
                            documentData?.country || ''
                          ).toLowerCase()}`"
                          role="img"
                          :aria-label="
                            countries[documentData?.country?.toLowerCase()]
                          "></span>
                      </button>
                    </TooltipTrigger>
                    <TooltipContent>
                      <p>
                        {{ countries[documentData?.country.toLowerCase()] }}
                      </p>
                    </TooltipContent>
                  </Tooltip>
                </TooltipProvider>
              </div>
            </div>
            <a
              class="group hidden sm:flex items-center gap-1 text-[10px] text-muted-foreground whitespace-nowrap overflow-hidden hover:text-foreground transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1 rounded"
              target="_blank"
              rel="noopener noreferrer"
              :href="documentData?.url as string"
              :aria-label="`Open tracked page: ${removeHttpsFromUrl(documentData?.tracked_page_url || '')} (opens in new tab)`">
              <span class="overflow-hidden text-ellipsis">
                {{ removeHttpsFromUrl(documentData?.tracked_page_url || '') }}
              </span>
              <LucideExternalLink
                class="w-2.5 h-2.5 shrink-0 opacity-0 group-hover:opacity-100 transition-opacity"
                aria-hidden="true" />
            </a>
          </div>
        </div>
      </template>
      <template
        name="header_center"
        v-if="documentData"
        v-slot:header_center>
        <div class="flex justify-center w-full text-xs print:hidden">
          <Tabs
            default-value="account"
            v-model="mode">
            <TabsList class="grid w-full grid-cols-2">
              <TabsTrigger
                class="px-2 h-7 w-[68px] rounded text-xs text-primary transition-colors"
                value="edit">
                Edit
              </TabsTrigger>
              <TabsTrigger
                class="px-2 h-7 w-[68px] rounded text-xs text-primary transition-colors"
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
        <div class="flex gap-2 print:hidden">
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

    <div
      class="flex justify-center self-stretch mt-14 w-full max-w-full overflow-x-hidden print:mt-0">
      <!-- Desktop Sidebar - Fixed on left -->
      <aside
        id="navigation"
        aria-label="Table of contents"
        class="w-72 px-4 py-8 fixed left-0 top-12 print:hidden hidden lg:block"
        :class="{ invisible: mode === 'preview' }">
        <div
          class="color-bg rounded-lg shadow-sm-strong h-[calc(100vh-100px)] overflow-y-auto">
          <DocumentSidebar />
        </div>
      </aside>

      <div
        class="w-full max-w-[932px] ml-0 lg:ml-72 xl:ml-36 2xl:ml-0 px-4 py-8 flex-1 flex flex-col gap-12 print:ml-0 print:max-w-[816px]">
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
import {
  LucideArrowLeft,
  LucideExternalLink,
  LucideRotateCw,
  LucideMenu
} from 'lucide-vue-next'
import {
  Sheet,
  SheetContent,
  SheetTrigger,
  SheetHeader,
  SheetTitle
} from '~/components/ui/sheet'
import { Button } from '~/components/ui/button'
import { SEOStructure } from '~/components/Document'
import type { DocumentMetadata } from '~/types/metadata'
import { useSingleDocumentStore } from '~/store/singleDocument'
import { removeHttpsFromUrl } from '~/utils'
import type { DocumentListingItem } from '~/types/document'
import { countries, languages } from '~/constants/general'
import { eventbus } from '~/utils/eventbus'

const mode = defineModel({ default: 'edit' })
const isMobileSidebarOpen = ref(false)

const route = useRoute()
const documentID = <string>route.params.id

useDocumentMeta(documentID, 'brief')

const { toast } = useToast()

const step = ref(0)

const {
  getDocument,
  getDocumentOverview,
  getDocumentPerformance,
  getDocumentKeywordAnalysis,
  getDocumentMetadata,
  getDocumentCompetitorAnalysis,
  getDocumentSEOStructure
} = useDocumentStore()

const { setDocument } = useSingleDocumentStore()

const documentData = ref<DocumentListingItem | null>(null)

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

const sectionEditState = reactive<
  Record<string, { isEditing: boolean; dirty: boolean }>
>({})

const isEditingAnySection = computed(() =>
  Object.values(sectionEditState).some((s) => s.isEditing)
)

const pendingPrint = ref(false)
const pendingMode = ref<'edit' | 'preview' | null>(null)
const suppressModeGuard = ref(false)

watch(
  () => mode.value,
  (next, prev) => {
    if (suppressModeGuard.value) return
    if (prev === undefined) return

    // Guard switching to preview while any section editor is active.
    if (prev === 'edit' && next === 'preview' && isEditingAnySection.value) {
      pendingMode.value = 'preview'

      suppressModeGuard.value = true
      mode.value = 'edit'
      nextTick(() => {
        suppressModeGuard.value = false
      })

      eventbus.emit('document:request-discard-section-edits', {
        documentId: documentID,
        reason: 'preview'
      })
    }
  }
)

onMounted(async () => {
  window.addEventListener('scroll', handleScroll)

  eventbus.on('document:section-edit-state', (payload: any) => {
    if (!payload?.documentId || payload.documentId !== documentID) return
    if (!payload?.section) return
    sectionEditState[payload.section] = {
      isEditing: !!payload.isEditing,
      dirty: !!payload.dirty
    }
  })

  try {
    documentData.value = await getDocument(documentID)
    if (!documentData.value) {
      console.error('[DEBUG] Failed to load document data')
      return
    }

    setDocument({
      id: documentData.value.id,
      url: documentData.value.url ?? '',
      focus_keyword: documentData.value.focus_keyword,
      page_type: documentData.value.page_type,
      country: documentData.value.country,
      language: documentData.value.language,
      tenant_id: documentData.value.tenant_id
    })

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

    // Set dynamic meta tags after data is loaded
    if (documentData.value) {
      useDocumentMeta(documentID, 'brief', documentData.value)
    }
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
  if (mode.value === 'edit' && isEditingAnySection.value) {
    pendingPrint.value = true
    eventbus.emit('document:request-discard-section-edits', {
      documentId: documentID,
      reason: 'preview'
    })
    return
  }

  mode.value = 'preview'
  setTimeout(() => {
    window.print()
  }, 1000)
}

onMounted(() => {
  eventbus.on('document:discard-section-edits-confirmed', (payload: any) => {
    if (!payload?.documentId || payload.documentId !== documentID) return
    if (payload?.reason !== 'preview') return
    if (pendingMode.value === 'preview') {
      pendingMode.value = null
      suppressModeGuard.value = true
      mode.value = 'preview'
      nextTick(() => {
        suppressModeGuard.value = false
      })
      return
    }

    if (!pendingPrint.value) return
    pendingPrint.value = false

    suppressModeGuard.value = true
    mode.value = 'preview'
    nextTick(() => {
      suppressModeGuard.value = false
      setTimeout(() => {
        window.print()
      }, 1000)
    })
  })

  eventbus.on('document:discard-section-edits-cancelled', (payload: any) => {
    if (!payload?.documentId || payload.documentId !== documentID) return
    if (payload?.reason !== 'preview') return
    pendingPrint.value = false
    pendingMode.value = null
  })
})

// reprocessDocument removed (unused)
</script>

<style></style>

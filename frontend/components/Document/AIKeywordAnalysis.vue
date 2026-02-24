<template>
  <DocumentSection
    title="AI Keyword Analysis"
    id="document_ai_keyword_analysis"
    v-show="previewState || mode === 'edit'">
    <template v-slot:icon>
      <LucideTextSelect
        :stroke-width="1"
        :size="16" />
    </template>
    <template
      v-slot:button
      v-if="mode === 'edit'">
      <Sheet
        @update:open="sheetOpen"
        v-if="!loading && data?.keyword_number_1 !== true">
        <SheetTrigger as-child>
          <Button>
            Open Keyword Analysis
            <LucideMoveDiagonal
              class="ml-1"
              :size="16"
              :stroke-width="1" />
          </Button>
        </SheetTrigger>
        <SheetContent
          class="h-screen p-0"
          side="bottom">
          <SheetHeader class="px-3 py-2 border-b">
            <SheetTitle class="text-sm flex gap-3 items-center">
              <div
                variant="outline"
                class="w-9 h-9 rounded-lg border bg-background flex items-center justify-center shrink-0">
                <LucideTextSelect
                  :size="20"
                  :stroke-width="1.5"
                  class="w-5 h-5" />
              </div>
              Keyword Analysis
            </SheetTitle>
          </SheetHeader>
          <div class="mb-8 p-3 overflow-auto h-[calc(100vh-56px)]">
            <div class="px-2 col-span-2 text-sm">
              <DocumentDataTable
                ref="advancedDataTableRef"
                :data="keywordSuggestionsTemp"
                :competitors="competitors"
                :mode="'advanced'"
                :show_similarity="true"
                :scoring="scoring"
                :loading="advancedLoading"
                @suggestion-status-change="suggetionChanged"
                @scoreValuesSave="scoreValuesSave"
                @newKeywordsAdded="newKeywordsAdded" />
            </div>
          </div>
        </SheetContent>
      </Sheet>
    </template>
    <div
      class="color-bg p-4 rounded-lg shadow-sm-strong"
      v-if="!loading && data">
      <DocumentEditSection
        :section-title="'Section'"
        :editText="data!.section_text.trim()"
        section="keyword_analysis"
        :mode="mode"
        :preview-state="previewState"
        v-if="data.keyword_number_1 != true"
        @update:preview-state="updatePreviewState" />

      <div
        class="border rounded-lg my-8"
        id="document_ai_keyword_analysis_suggestions"
        v-show="previewState">
        <div class="text-sm font-semibold border-b p-4">
          AI Related keyword suggestions
        </div>
        <div class="p-2 text-sm">
          <DocumentDataTable
            :loading="loadingTable"
            :isNumberOne="data.keyword_number_1"
            :mode="'basic'"
            :data="selectedSuggestions"
            :show_similarity="true"
            :competitors="competitors" />
        </div>
      </div>

      <div
        class="border rounded-lg"
        id="document_ai_keyword_analysis_placements"
        v-show="previewState">
        <div class="border-b p-4 flex justify-between">
          <span class="text-sm font-semibold">
            AI Keyword placement suggestions
          </span>
          <Button
            variant="outline"
            @click="recalculate"
            v-if="data.keyword_number_1 != true && mode === 'edit'"
            :disabled="keywordPlacementSuggestionsLoading">
            {{ keywordPlacementSuggestionsLoading ? 'Updating' : 'Update' }}
            <LucideLoader2
              v-if="keywordPlacementSuggestionsLoading"
              class="ml-2 animate-spin"
              :stroke-width="1" />
          </Button>
        </div>
        <div class="p-4 text-sm flex flex-col gap-1">
          <div v-if="showAlert">
            <Alert :variant="'info'">
              <div class="flex gap-3">
                <LucideInfo
                  stroke-width="1"
                  :size="18" />
                <AlertDescription>
                  <div>Related keyword list updated!</div>
                  <div>
                    <button
                      class="underline color-text-interactive"
                      @click="recalculate">
                      Update all the suggestions
                    </button>
                  </div>
                </AlertDescription>
              </div>
            </Alert>
          </div>

          <!-- Show skeleton loaders when loading and no placements -->
          <div
            v-if="
              keywordPlacementSuggestionsLoading &&
              keywordPlacementSuggestions.length === 0
            "
            class="space-y-4">
            <!-- Skeleton for headings and keyword pills -->
            <div
              v-for="i in 5"
              :key="i"
              class="space-y-2">
              <!-- Heading skeleton -->
              <div class="flex items-center gap-2">
                <Skeleton class="h-4 w-4 rounded" />
                <Skeleton class="h-4 w-16 rounded" />
                <Skeleton class="h-4 flex-1 rounded" />
              </div>

              <!-- Keyword pills skeleton -->
              <div class="ml-6 flex flex-wrap gap-2">
                <Skeleton
                  v-for="j in 3"
                  :key="j"
                  class="h-6 w-24 rounded-full" />
              </div>
            </div>
          </div>

          <!-- Show actual placements -->
          <DocumentKeywordPlacementSuggestion
            v-for="(suggestion, index) in keywordPlacementSuggestions"
            v-else-if="keywordPlacementSuggestions.length > 0"
            :data="data!.keyword_suggestions"
            :suggestion="suggestion"
            :loading="keywordPlacementSuggestionsLoading"
            :mode="mode"
            :key="index" />

          <div
            class="relative"
            v-else>
            <div
              v-for="element in 5"
              :key="element"
              class="flex flex-col gap-3 my-4">
              <div class="flex items-center gap-2">
                <Skeleton class="animate-none h-4 w-4" />
                <Skeleton class="animate-none h-4 w-16" />
                <Skeleton class="animate-none h-4 flex-1" />
              </div>
              <div class="ml-6 flex flex-wrap gap-2">
                <Skeleton class="animate-none h-6 w-24 rounded-full" />
                <Skeleton class="animate-none h-6 w-24 rounded-full" />
                <Skeleton class="animate-none h-6 w-24 rounded-full" />
              </div>
            </div>
            <div
              class="absolute w-full h-full flex items-center justify-center top-0 left-0 pb-12">
              <div class="py-6 px-8 color-bg-info-muted flex gap-2">
                <InfoIcon
                  :strokeWidth="1"
                  :size="24" />
                {{
                  data.keyword_number_1 === true
                    ? 'The page is already at the top rank- #1. No keyword placement suggestions will be generated.'
                    : "We're having trouble retrieving data from one or more sources. Please try again later"
                }}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <DocumentSectionLoader
      v-if="loading"
      title="AI Keyword analysis is loading... " />
    <Separator
      class="print:hidden mt-12"
      v-if="mode === 'edit' || data?.display" />
  </DocumentSection>
</template>

<script lang="ts" setup>
import {
  InfoIcon,
  LucideInfo,
  LucideLoader2,
  LucideMoveDiagonal,
  LucideTextSelect
} from 'lucide-vue-next'
import { useDocumentStore } from '~/store/document'
import { useToast } from '~/components/ui/toast'
import { Skeleton } from '~/components/ui/skeleton'
import { DocumentService } from '~/services/documentService'

const { toast } = useToast()
const { getDocumentKeywordAnalysis, updateScoring } = useDocumentStore()

const props = defineProps<{
  data: DocumentKeywordAnalysis | null
  loading: boolean
  mode: string
}>()

const route = useRoute()
const document_id = route.params.id as string

const competitors = ref<Competitor[]>([])

const scoring = ref('')

const keywordSuggestions = ref<KeywordData[]>([])
const keywordSuggestionsTemp = ref<KeywordData[]>([])
const keywordPlacementSuggestions = ref<KeywordPacementHeading[]>([])

const showAlert = ref(false)

const previewState = ref(props.data?.display ?? false)

const tableDataChanged = ref(false)

watch(
  props,
  async (newProps, oldProps) => {
    if (newProps.data && newProps.data?.display != undefined) {
      previewState.value =
        newProps.data.display ||
        (newProps.data.keyword_number_1 != undefined &&
          newProps.data.keyword_number_1)
    }
    if (
      newProps.data &&
      newProps.data.keyword_suggestions &&
      newProps.data.keyword_suggestions.data
    ) {
      keywordSuggestions.value = newProps.data.keyword_suggestions.data
    }
    if (newProps.data && newProps.data.keyword_placement_suggestions) {
      keywordPlacementSuggestions.value =
        newProps.data!.keyword_placement_suggestions
    }
    if (
      newProps.data &&
      newProps.data.keyword_suggestions &&
      newProps.data.keyword_suggestions.competitors
    ) {
      competitors.value = newProps.data.keyword_suggestions.competitors
      scoring.value = newProps.data.scoring
    }
  },
  { once: true }
)

const updatePreviewState = (newState: boolean) => {
  previewState.value = newState
}

const mode = computed(() => props.mode)

const selectedSuggestions = computed<KeywordData[]>(() => {
  if (keywordSuggestions.value) {
    return keywordSuggestions.value.filter((item: KeywordData) => {
      return item.suggested === true
    })
  } else {
    return []
  }
})

const suggetionChanged = (suggestion: KeywordData, status: boolean) => {
  tableDataChanged.value = true
  showAlert.value = true
  keywordSuggestions.value = keywordSuggestions.value.map((item) => {
    if (suggestion.keyword == item.keyword) {
      item.suggested = status
    }
    return item
  })
}

const scoreValuesSave = async (scoreConstants) => {
  tableDataChanged.value = true
  try {
    // Then try to save to the backend
    await updateScoring(document_id, scoreConstants)
    scoring.value = {
      ...scoring.value,
      weights: [
        (scoreConstants.intent / 100).toFixed(2),
        (scoreConstants.volume / 100).toFixed(2),
        (scoreConstants.gap / 100).toFixed(2),
        (scoreConstants.similarity / 100).toFixed(2),
        (scoreConstants.difficulty / 100).toFixed(2)
      ]
    }

    // Show success toast
    toast({
      title: 'Scoring updated',
      variant: 'success'
    })
  } catch (error) {
    console.error('Error toggling preview:', error)

    // Show error toast
    toast({
      title: 'Error',
      description: 'Failed to update section display. Please try again.',
      variant: 'destructive'
    })
  }

  keywordSuggestions.value = keywordSuggestions.value.map((item) => {
    const score = getCalculatedScore(item, scoreConstants)
    return { ...item, score: score }
  })
}

const keywordPlacementSuggestionsLoading = ref(false)
const pollingStatus = ref('')
const pollingTimeoutId = ref<NodeJS.Timeout | null>(null)

const recalculate = async () => {
  keywordPlacementSuggestionsLoading.value = true

  // Clear existing placements to show skeleton loaders
  keywordPlacementSuggestions.value = []

  // Clear any existing polling
  if (pollingTimeoutId.value) {
    clearTimeout(pollingTimeoutId.value)
    pollingTimeoutId.value = null
  }

  // Trigger the recalculation
  const response = await DocumentService.recalculatePlacements(document_id)
  if (response.status === 'success') {
    toast({
      title: 'Processing...',
      description: 'Keyword placement recalculation has been started',
      variant: 'default'
    })

    const jobID = response.job_id
    // Poll the job status until it is completed
    pollRecalculatePlacements(jobID)
  } else {
    keywordPlacementSuggestionsLoading.value = false
    toast({
      title: 'Error',
      description: 'Failed to recalculate keyword placements',
      variant: 'destructive'
    })
  }
}

const loadingTable = ref(false)
const advancedLoading = ref(true)
const sheetOpen = (openState: boolean) => {
  if (openState === false) {
    if (tableDataChanged.value === true) {
      setTimeout(() => {
        loadingTable.value = true
        keywordSuggestionsTemp.value = []
        advancedLoading.value = false
      }, 0)

      // Fake loading state
      setTimeout(() => {
        loadingTable.value = false
      }, 2000) // 3000 milliseconds = 3 seconds
    }
  } else {
    advancedLoading.value = true
    setTimeout(() => {
      tableDataChanged.value = false

      keywordSuggestionsTemp.value = JSON.parse(
        JSON.stringify(keywordSuggestions.value)
      )
      advancedLoading.value = false
    }, 0)
  }
}

const advancedDataTableRef = ref<any>(null)

const newKeywordsAdded = (taskResponse: TaskResponse) => {
  const jobID = taskResponse.job_id
  const keywords = taskResponse.keywords
  loadingTable.value = true
  const {
    data: jobData,
    error: jobError,
    start,
    stop
  } = usePolling(async () => {
    const response = await DocumentService.taskInfo(jobID)

    if (response.status === 'complete') {
      try {
        const responseKeywords = await DocumentService.getKeywordsByIDs(
          document_id,
          keywords.map((keyword) => keyword.id)
        )
        keywordSuggestions.value = [
          ...responseKeywords,
          ...keywordSuggestions.value
        ]
        if (advancedDataTableRef.value) {
          advancedDataTableRef.value.fillNewKeywords(responseKeywords)
        }
        loadingTable.value = false
      } catch (error) {
        console.error('Error getting keywords by IDs:', error)
      }
      stop()
    }
    return response
  }, 1000)

  start()
}

const pollRecalculatePlacements = async (jobID: string) => {
  const taskInfo = await DocumentService.taskInfo(jobID)
  if (taskInfo.status === 'complete') {
    // Clear polling timeout
    if (pollingTimeoutId.value) {
      clearTimeout(pollingTimeoutId.value)
      pollingTimeoutId.value = null
    }

    toast({
      title: 'Success',
      description: 'Keyword placement recalculation has been completed',
      variant: 'success'
    })

    // Fetch the updated keyword analysis data
    const { data: updatedData, error } =
      await getDocumentKeywordAnalysis(document_id)

    // Check if we have non-empty placement suggestions
    if (
      !error &&
      updatedData &&
      updatedData.keyword_placement_suggestions &&
      updatedData.keyword_placement_suggestions.length > 0
    ) {
      keywordPlacementSuggestions.value =
        updatedData.keyword_placement_suggestions
    }
    keywordPlacementSuggestionsLoading.value = false
  } else {
    pollingTimeoutId.value = setTimeout(() => {
      pollRecalculatePlacements(jobID)
    }, 3000)
  }
}

// Cleanup polling on component unmount
onUnmounted(() => {
  if (pollingTimeoutId.value) {
    clearTimeout(pollingTimeoutId.value)
    pollingTimeoutId.value = null
  }
  keywordPlacementSuggestionsLoading.value = false
})
</script>

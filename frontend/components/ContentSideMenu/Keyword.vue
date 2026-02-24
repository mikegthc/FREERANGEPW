<template>
  <div class="flex flex-col h-full">
    <div class="flex p-4 items-center gap-2 self-stretch border-b color-border">
      <LucideTextSelect class="w-4 h-4" />
      <span class="text-sm font-semibold flex-1">Keywords</span>
      <Sheet
        v-if="contentStore.keywordsAnalysis?.keyword_suggestions?.data"
        @update:open="sheetOpen"
        :open="sheetOpenState">
        <SheetTrigger as-child>
          <Button
            :variant="'outline'"
            class="ml-auto text-xs px-2 py-2 h-8 color-text-muted">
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
          <SheetHeader class="px-3 py-2 shadow-sm border-b">
            <SheetTitle class="text-sm flex gap-2 items-center">
              <div
                class="w-9 h-9 rounded-lg border bg-background flex items-center justify-center shrink-0">
                <LucideTextSelect
                  :size="16"
                  :stroke-width="1" />
              </div>
              Keyword Analysis
            </SheetTitle>
          </SheetHeader>
          <div class="mb-8 p-3 overflow-auto h-[calc(100vh-56px)]">
            <div class="px-2 col-span-2 text-sm">
              <DocumentDataTable
                ref="advancedDataTableRef"
                :data="contentStore.keywordsAnalysis?.keyword_suggestions.data"
                :competitors="
                  contentStore.keywordsAnalysis?.keyword_suggestions.competitors
                "
                :briefId="contentStore.document?.brief_id"
                :mode="'advanced'"
                :show_similarity="true"
                :scoring="scoringData"
                @scoreValuesSave="scoreValuesSave($event)"
                @suggestion-status-change="refreshKeywordData"
                @newKeywordsAdded="newKeywordsAdded" />
            </div>
          </div>
        </SheetContent>
      </Sheet>
      <button
        @click="emit('onClose')"
        class="p-2"
        aria-label="Close Keywords Side Menu">
        <LucideX class="w-4 h-4" />
      </button>
    </div>
    <div class="w-full p-2 border-b">
      <div class="flex gap-2">
        <Select v-model="usedStatusFilter">
          <SelectTrigger class="h-7 text-xs w-24 color-text-muted">
            <SelectValue placeholder="ALL" />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              <SelectItem value="ALL">All</SelectItem>
              <SelectItem value="used">Used</SelectItem>
              <SelectItem value="unused">Unused</SelectItem>
            </SelectGroup>
          </SelectContent>
        </Select>
        <div class="relative flex-1">
          <LucideSearch
            :size="14"
            :stroke-width="2"
            class="absolute left-2 top-1/2 -translate-y-1/2 text-zinc-400" />
          <Input
            v-model="searchQuery"
            type="text"
            placeholder="Search..."
            aria-label="Search"
            class="h-7 text-xs pl-7 pr-2 py-1" />
        </div>
        <ContentSideMenuKeywordFilterPopover @applyFilters="applyFilters" />
      </div>
    </div>
    <div class="flex p-4 flex-col items-start self-stretch overflow-auto">
      <div
        class="flex pb-2 items-center gap-2 self-stretch text-xs text-zinc-500">
        Focus Keyword
      </div>

      <div
        class="flex items-center gap-2 p-2 w-full relative hover:bg-muted transition-colors border-b group">
        <TooltipProvider>
          <Tooltip>
            <TooltipTrigger as-child>
              <button
                class="text-xs text-muted-foreground shrink-0 min-w-11 text-center cursor-default">
                {{ focusKeywordCount }} / {{ focusKeywordRecomendedCount }}
              </button>
            </TooltipTrigger>
            <TooltipContent>
              <p>
                Current usage: {{ focusKeywordCount }}
                <br />
                Average usage: {{ focusKeywordRecomendedCount }}
              </p>
              <TooltipArrow
                class="fill-black"
                :width="8" />
            </TooltipContent>
          </Tooltip>
        </TooltipProvider>
        <div class="flex-1 min-w-0">
          <p class="text-sm text-foreground">
            {{ contentStore.document?.focus_keyword }}
          </p>
        </div>
        <div
          class="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
          <TooltipProvider>
            <Tooltip>
              <TooltipTrigger as-child>
                <button
                  class="flex items-center justify-center rounded-md size-7 hover:bg-muted cursor-pointer"
                  data-state="closed"
                  data-slot="tooltip-trigger"
                  @click="
                    copyToClipboard(contentStore.document?.focus_keyword || '')
                  "
                  aria-label="Copy to clipboard">
                  <LucideCopy class="w-4 h-4" />
                </button>
              </TooltipTrigger>
              <TooltipContent>
                Copy to clipboard
                <TooltipArrow
                  class="fill-black"
                  :width="8" />
              </TooltipContent>
            </Tooltip>
          </TooltipProvider>
        </div>
      </div>

      <div
        class="flex pt-4 pb-2 items-center gap-2 self-stretch text-xs text-zinc-500">
        Suggested Keywords
      </div>

      <!-- Loading state for keyword list -->
      <div
        v-if="isLoading"
        class="flex items-center gap-2 p-2 text-xs text-zinc-500">
        <LucideLoader class="w-4 h-4 animate-spin" />
        Loading keyword suggestions...
      </div>

      <div
        v-else-if="isRefreshing"
        class="flex items-center gap-2 p-2 text-xs text-zinc-500">
        <LucideLoader class="w-4 h-4 animate-spin" />
        Refreshing keyword suggestions...
      </div>

      <template v-else>
        <div
          v-for="suggestion in filteredKeywords"
          :key="suggestion.id"
          class="group relative shrink-0 w-full rounded-md">
          <div
            class="flex items-center gap-2 p-2 w-full relative hover:bg-muted transition-colors border-b">
            <TooltipProvider>
              <Tooltip>
                <TooltipTrigger as-child>
                  <span
                    class="text-xs text-muted-foreground shrink-0 min-w-11 text-right cursor-default">
                    {{ suggestion.keywords_in_editor }} /
                    {{ suggestion.recomendedKeywordCount }}
                  </span>
                </TooltipTrigger>
                <TooltipContent :side="'left'">
                  <p>
                    Current usage: {{ suggestion.keywords_in_editor }}
                    <br />
                    Average usage: {{ suggestion.recomendedKeywordCount }}
                  </p>
                  <TooltipArrow
                    class="fill-black"
                    :width="8" />
                </TooltipContent>
              </Tooltip>
            </TooltipProvider>

            <div class="flex items-center gap-2">
              <ContentSideMenuKeywordPopover
                :suggestion="suggestion"
                :scoring="scoringData" />
            </div>
            <div class="flex-1 min-w-0">
              <p class="text-sm text-foreground">{{ suggestion.keyword }}</p>
            </div>
            <div
              class="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
              <TooltipProvider>
                <Tooltip>
                  <TooltipTrigger as-child>
                    <button
                      class="flex items-center justify-center rounded-md size-7 hover:bg-muted cursor-pointer"
                      @click="removeFromSuggestions(suggestion)"
                      aria-label="Remove from suggestions">
                      <LucideListX class="w-4 h-4 text-muted-foreground" />
                    </button>
                  </TooltipTrigger>
                  <TooltipContent>
                    Remove from suggestions
                    <TooltipArrow
                      class="fill-black"
                      :width="8" />
                  </TooltipContent>
                </Tooltip>
              </TooltipProvider>
              <TooltipProvider>
                <Tooltip>
                  <TooltipTrigger as-child>
                    <button
                      class="flex items-center justify-center rounded-md size-7 hover:bg-muted cursor-pointer"
                      @click="copyToClipboard(suggestion.keyword)"
                      aria-label="Copy to clipboard">
                      <LucideCopy class="w-4 h-4" />
                    </button>
                  </TooltipTrigger>
                  <TooltipContent>
                    Copy to clipboard
                    <TooltipArrow
                      class="fill-black"
                      :width="8" />
                  </TooltipContent>
                </Tooltip>
              </TooltipProvider>
            </div>
          </div>
        </div>
      </template>
    </div>
  </div>
</template>

<script lang="ts" setup>
import {
  LucideCopy,
  LucideSlidersHorizontal,
  LucideListX,
  LucideLoader,
  LucideMoveDiagonal,
  LucideSearch,
  LucideTextSelect,
  LucideX
} from 'lucide-vue-next'
import { storeToRefs } from 'pinia'
import { useContentStore } from '~/store/content'
import { useSeoStructureStore } from '~/store/seoStructure'
import type { Scoring } from '~/types/metadata'
import { useToast } from '@/components/ui/toast'
import { DocumentService } from '~/services/documentService'

const { toast } = useToast()

const emit = defineEmits(['onClose'])

const contentStore = useContentStore()
const seoStructureStore = useSeoStructureStore()

const usedStatusFilter = ref('ALL')
const searchQuery = ref('')

const sheetOpenState = ref(false)

// Filter state for advanced filters
type MetricLevel = 'High' | 'Medium' | 'Low'
const rankabilityFilters = ref<MetricLevel[]>([])
const opportunityFilters = ref<MetricLevel[]>([])
const strategicFitFilters = ref<MetricLevel[]>([])

// Get density calculated keywords from store
const { densityCalculatedKeywords, wordCount } = storeToRefs(seoStructureStore)

const { removeDensityCalculatedKeyword } = seoStructureStore

// Loading = keyword suggestions not fetched yet for this doc.
const isLoading = computed(() => {
  return contentStore.keywordsAnalysis?.keyword_suggestions?.data == null
})

// Refreshing = this component is actively refetching/recalculating.
const isRefreshing = ref(false)

const refreshKeywordsAndRecalc = async () => {
  if (isRefreshing.value) return
  if (!contentStore.document?.brief_id) return

  isRefreshing.value = true
  try {
    await contentStore.refreshKeywordData()
    await seoStructureStore.calculateKeywordDensitiesAndCounts()
  } finally {
    isRefreshing.value = false
  }
}

// If this panel mounts before keyword suggestions are loaded, the initial
// `calculateKeywordDensitiesAndCounts()` can run with `[]` and never re-run.
// Recalculate whenever the underlying data becomes available/changes.
watch(
  () => [
    contentStore.keywordsAnalysis?.keyword_suggestions?.data?.length ?? 0,
    contentStore.competitorAnalysis?.competitors?.length ?? 0,
    wordCount.value
  ],
  () => {
    seoStructureStore.calculateKeywordDensitiesAndCounts()
  },
  { immediate: true, flush: 'post' }
)

// Get suggested keywords with their ratios from the store
const keywordsMapped = computed(() => {
  // Keep original reactive items (avoid spreading into plain objects)
  // so in-place updates to keyword fields reflect immediately in the UI.
  return densityCalculatedKeywords.value.filter(
    (item) => item.suggested === true
  )
})

const filteredKeywords = computed(() => {
  const query = searchQuery.value.trim().toLowerCase()

  let filtered = keywordsMapped.value
  // Filter by search query
  if (query) {
    filtered = filtered.filter((h: any) =>
      (h?.keyword ?? '').toLowerCase().includes(query)
    )
  }

  // Filter by usage status
  if (usedStatusFilter.value !== 'ALL') {
    if (usedStatusFilter.value === 'used') {
      filtered = filtered.filter((k: any) => k?.keywords_in_editor > 0)
    } else {
      filtered = filtered.filter((k: any) => k?.keywords_in_editor === 0)
    }
  }

  // Filter by rankability
  if (rankabilityFilters.value.length > 0) {
    filtered = filtered.filter((k: any) =>
      rankabilityFilters.value.includes(k?.rankability_label as MetricLevel)
    )
  }

  // Filter by opportunity
  if (opportunityFilters.value.length > 0) {
    filtered = filtered.filter((k: any) =>
      opportunityFilters.value.includes(k?.opportunity_label as MetricLevel)
    )
  }

  // Filter by strategic fit
  if (strategicFitFilters.value.length > 0) {
    filtered = filtered.filter((k: any) =>
      strategicFitFilters.value.includes(k?.strategic_fit_label as MetricLevel)
    )
  }

  return filtered
})

// Get focus keyword with its ratio from the store
const focusKeywordData = computed(() => {
  const focusKeyword = contentStore.document?.focus_keyword
  if (!focusKeyword) return null

  const keyword = densityCalculatedKeywords.value.find(
    (item) => item.keyword === focusKeyword
  )
  if (!keyword) return null

  return {
    ...keyword,
    count: countKeywordsEditor(keyword.keyword)
  }
})

const focusKeywordCount = computed(() => {
  return focusKeywordData.value?.count ?? 0
})

const focusKeywordRecomendedCount = computed(() => {
  return focusKeywordData.value?.recomendedKeywordCount ?? 0
})

const sheetOpen = async (openState: boolean) => {
  if (openState === false) {
    sheetOpenState.value = false
    if (tableDataChanged.value === true) {
      await refreshKeywordsAndRecalc()
    }
  } else {
    sheetOpenState.value = true
  }
}

const tableDataChanged = ref(false)

const refreshKeywordData = () => {
  tableDataChanged.value = true
}

const scoringData = computed<{ defaults: number[]; weights: number[] }>(() => {
  return {
    defaults:
      contentStore.documentMetadata?.default_keyword_scoring_weights || [],
    weights: contentStore.documentMetadata?.keyword_scoring_weights || []
  }
})

const countKeywordsEditor = (keyword: string) => {
  const editor = document.getElementById('tiptap_editor')
  if (!editor) return 0
  if (!keyword) return 0

  // Use innerText to preserve some formatting, or fallback to textContent
  let text = editor.innerText ?? editor.textContent ?? ''
  if (!text) return 0

  // Normalize whitespace: replace all whitespace (including newlines, tabs) with spaces
  // This ensures word boundaries work correctly even when text is split across lines
  text = text.replace(/\s+/g, ' ').trim()

  // Escape special regex characters in the keyword
  const escapedKeyword = keyword.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

  // Use word boundaries to match whole words only
  // \b matches at word boundaries (between word characters \w and non-word characters)
  const regex = new RegExp(`\\b${escapedKeyword}\\b`, 'gi')
  const matches = text.match(regex)

  return matches ? matches.length : 0
}

const applyFilters = (filters: {
  rankabilityFilters: MetricLevel[]
  opportunityFilters: MetricLevel[]
  strategicFitFilters: MetricLevel[]
}) => {
  rankabilityFilters.value = filters.rankabilityFilters
  opportunityFilters.value = filters.opportunityFilters
  strategicFitFilters.value = filters.strategicFitFilters
}

const removeFromSuggestions = async (suggestion: KeywordData) => {
  let toastMessage = ''
  try {
    //suggestion.suggested = !suggestion.suggested
    const data: any = await $fetch(`/api/keywords/${suggestion.id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: { suggested: !suggestion.suggested }
    })
    removeDensityCalculatedKeyword(suggestion.id)
    await refreshKeywordsAndRecalc()
    toastMessage = 'Keyword removed from the brief'
    toast({
      variant: 'success',
      title: toastMessage
    })
  } catch (error) {
    //suggestion.suggested = !suggestion.suggested
    toastMessage = 'Server error'
    toast({
      variant: 'destructive',
      title: toastMessage
    })
  }
}

const scoreValuesSave = async (scoreConstants) => {
  tableDataChanged.value = true
  try {
    // Then try to save to the backend
    if (!contentStore.document?.brief_id) return

    const payload = [
      scoreConstants.intent / 100,
      scoreConstants.volume / 100,
      scoreConstants.gap / 100,
      scoreConstants.similarity / 100,
      scoreConstants.difficulty / 100
    ]

    await DocumentService.updateScoring(
      contentStore.document?.brief_id.toString(),
      payload
    )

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
}

const advancedDataTableRef = ref<any>(null)

const newKeywordsAdded = (taskResponse: TaskResponse) => {
  const jobID = taskResponse.job_id
  const keywords = taskResponse.keywords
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
          contentStore.document?.brief_id.toString(),
          keywords.map((keyword) => keyword.id)
        )
        if (advancedDataTableRef.value) {
          advancedDataTableRef.value.fillNewKeywords(responseKeywords)
        }
        if (sheetOpenState.value === true) {
          refreshKeywordData()
        } else {
          await refreshKeywordsAndRecalc()
        }
        refreshKeywordData()
      } catch (error) {
        console.error('Error getting keywords by IDs:', error)
      }
      stop()
    }
    return response
  }, 1000)

  start()
}

onMounted(() => {
  // Ensure calculations are done
  seoStructureStore.initializeCalculations()
  seoStructureStore.calculateIssues()
  seoStructureStore.calculateKeywordDensitiesAndCounts()
})
</script>

<template>
  <div class="flex flex-col h-full">
    <div class="flex p-4 items-center gap-2 self-stretch border-b color-border">
      <LucideTextSelect class="w-4 h-4" />
      <span class="text-sm font-semibold flex-1">Keywords</span>
      <Sheet
        v-if="contentStore.keywordsAnalysis?.keyword_suggestions?.data"
        @update:open="sheetOpen">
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
              <Button
                variant="outline"
                class="py-1 px-3">
                <LucideTextSelect
                  :size="16"
                  :stroke-width="1" />
              </Button>
              Keyword Analysis
            </SheetTitle>
          </SheetHeader>
          <div class="mb-8 p-3 overflow-auto h-[calc(100vh-56px)]">
            <div class="px-2 col-span-2 text-sm">
              <DocumentDataTable
                :data="contentStore.keywordsAnalysis?.keyword_suggestions.data"
                :competitors="
                  contentStore.keywordsAnalysis?.keyword_suggestions.competitors
                "
                :briefId="contentStore.document?.brief_id"
                :mode="'advanced'"
                :show_similarity="true"
                :scoring="scoringData"
                @suggestion-status-change="refreshKeywordData"
                @newKeywordsAdded="refreshKeywordData" />
            </div>
          </div>
        </SheetContent>
      </Sheet>
      <button
        @click="emit('onClose')"
        class="p-2">
        <LucideX class="w-4 h-4" />
      </button>
    </div>
    <div class="flex p-4 flex-col items-start self-stretch overflow-auto">
      <div
        class="flex pt-4 pb-2 items-center gap-2 self-stretch text-xs text-zinc-500">
        Focus Keyword
      </div>

      <div class="flex p-2 items-start gap-3 self-stretch">
        <div
          class="flex w-12 h-7 px-1 justify-center items-center rounded-md border text-center text-sm"
          :class="getNumberColorClasses(focusKeywordRatio, focusKeywordData)">
          {{ focusKeywordCount }}
        </div>
        <div class="flex justify-between items-center flex-1">
          <div>{{ contentStore.document?.focus_keyword }}</div>
        </div>
      </div>

      <div
        class="flex pt-4 pb-2 items-center gap-2 self-stretch text-xs text-zinc-500">
        Suggested Keywords
      </div>

      <!-- Loading state for keyword list -->
      <div
        v-if="isRefreshing"
        class="flex items-center gap-2 p-2 text-xs text-zinc-500">
        <LucideLoader class="w-4 h-4 animate-spin" />
        Refreshing keyword suggestions...
      </div>

      <div
        v-else
        class="flex p-2 items-center gap-3 self-stretch border-b color-border border-dashed"
        v-for="suggestion in keywordsMapped"
        :key="suggestion.id">
        <div
          class="flex w-12 h-7 px-1 justify-center items-center rounded-md border text-center text-sm"
          :class="getNumberColorClasses(suggestion.keyword_ratio, suggestion)">
          {{ suggestion.keywords_in_editor }}
        </div>
        <div class="flex justify-between items-center flex-1">
          <div>{{ suggestion.keyword }}</div>
        </div>
      </div>
    </div>
  </div>
</template>

<script lang="ts" setup>
import {
  LucideCopy,
  LucideHeading1,
  LucideLoader,
  LucideMoveDiagonal,
  LucideTextSelect,
  LucideX
} from 'lucide-vue-next'
import { storeToRefs } from 'pinia'
import { useContentStore } from '~/store/content'
import { useSeoStructureStore } from '~/store/seoStructure'
import type { Scoring } from '~/types/metadata'

const emit = defineEmits(['onClose'])

const contentStore = useContentStore()
const seoStructureStore = useSeoStructureStore()

// Get density calculated keywords from store
const { densityCalculatedKeywords, wordCount } = storeToRefs(seoStructureStore)

const isRefreshing = computed(() => !contentStore.keywordsAnalysis)

// Get suggested keywords with their ratios from the store
const keywordsMapped = computed(() => {
  return densityCalculatedKeywords.value
    .filter((item) => {
      return item.suggested === true
    })
    .map((item) => {
      return {
        ...item,
        count: countKeywordsEditor(item.keyword)
      }
    })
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

const focusKeywordRatio = computed(() => {
  return focusKeywordData.value?.keyword_ratio ?? undefined
})

const sheetOpen = async (openState: boolean) => {
  if (openState === false) {
    if (tableDataChanged.value === true) {
      if (!contentStore.document?.brief_id) return
      await contentStore.refreshKeywordData()
    }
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
    weights:
      contentStore.documentMetadata?.default_keyword_scoring_weights || []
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

/**
 * Get color classes based on keyword_ratio
 * Red (under-used a lot): ratio < 0.5
 * Amber (slightly low): 0.5 ≤ ratio < 0.9
 * Green (on target): 0.9 ≤ ratio ≤ 1.3
 * Purple (possible overuse): ratio > 1.3
 * Grey (N/A): no benchmark available (ratio is NaN or undefined)
 */
const getNumberColorClasses = (
  ratio: number | undefined,
  keyword: KeywordData | null | undefined
) => {
  console.log('ratio', ratio)
  console.log('keyword', keyword)
  // Grey (N/A): no benchmark available
  if (ratio === undefined || isNaN(ratio) || !isFinite(ratio)) {
    return 'color-border color-bg-subtle'
  }

  // Red (under-used a lot): ratio < 0.5
  if (ratio < 0.5) {
    return 'text-red-700 border-red-200 bg-red-50'
  }

  // Amber (slightly low): 0.5 ≤ ratio < 0.9
  if (ratio < 0.9) {
    return 'text-yellow-700 border-yellow-200 bg-yellow-50'
  }

  // Green (on target): 0.9 ≤ ratio ≤ 1.3
  if (ratio <= 1.3) {
    return 'text-emerald-700 border-green-200 bg-green-50'
  }

  // Purple (possible overuse): ratio > 1.3
  return 'text-purple-700 border-purple-200 bg-purple-50'
}

onMounted(() => {
  // Ensure calculations are done
  seoStructureStore.initializeCalculations()
  seoStructureStore.calculateIssues()
  seoStructureStore.calculateKeywordDensitiesAndCounts()
})
</script>

<template>
  <div class="flex flex-col h-full">
    <div
      class="flex p-4 items-center gap-2 self-stretch border-b border-zinc-200">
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
          :class="
            getNumberColorClasses(focusKeywordCount, focusKeywordAverageUsage)
          ">
          {{ focusKeywordCount }}/{{ focusKeywordAverageUsage }}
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
        class="flex p-2 items-center gap-3 self-stretch border-b border-zinc-200 border-dashed"
        v-for="suggestion in keywordsMapped"
        :key="suggestion.id">
        <div
          class="flex w-12 h-7 px-1 justify-center items-center rounded-md border text-center text-sm"
          :class="getNumberColorClasses(suggestion.count, suggestion.average)">
          {{ suggestion.count }}/{{ suggestion.average }}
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
import { useContentStore } from '~/store/content'
import type { Scoring } from '~/types/metadata'

const emit = defineEmits(['onClose'])

const contentStore = useContentStore()

const isRefreshing = computed(() => !contentStore.keywordsAnalysis)

const keywordsMapped = computed(() => {
  return contentStore.keywordsAnalysis?.keyword_suggestions.data
    .filter((item) => {
      return item.suggested === true
    })
    .map((item) => {
      return {
        ...item,
        count: countKeywordsEditor(item.keyword),
        average: getAvarageCompetitors(item.values)
      }
    })
})

const focusKeywordCount = computed(() => {
  return countKeywordsEditor(contentStore.document?.focus_keyword || '')
})

const focusKeywordAverageUsage = computed(() => {
  const keyword = contentStore.keywordsAnalysis?.keyword_suggestions.data.find(
    (item) => item.keyword === contentStore.document?.focus_keyword
  )
  if (!keyword) return 0
  console.log(keyword.values)
  return getAvarageCompetitors(keyword?.values)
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

const scoringData = computed<Scoring>(() => {
  return {
    default:
      contentStore.documentMetadata?.default_keyword_scoring_weights || [],
    weights:
      contentStore.documentMetadata?.default_keyword_scoring_weights || []
  }
})

const countKeywordsEditor = (keyword: string) => {
  const editor = document.getElementById('tiptap_editor')
  if (!editor) return 0

  let count = 0

  const text = editor.textContent || editor.innerText

  const escapedKeyword = keyword.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  const regex = new RegExp(`\\b${escapedKeyword}\\b`, 'gi')
  const matches = text.match(regex)
  count = matches ? matches.length : 0

  return count
}

const getAvarageCompetitors = (values: number[]) => {
  return Math.round(values.reduce((a, b) => a + b) / values.length)
}

const getNumberColorClasses = (count: number, average: number) => {
  let ratio = 0
  if (average == 0) {
    ratio = 1
  } else {
    ratio = count / average
  }

  if (ratio >= 0.8) {
    return 'text-emerald-700 border-green-200 bg-green-50' + ' ' + ratio
  } else if (ratio < 0.4) {
    return 'border-zinc-200 bg-zinc-50'
  } else {
    return 'text-yellow-700 border-yellow-200 bg-yellow-50'
  }
}
</script>

<template>
  <DocumentSection
    title="AI Keyword Analysis"
    id="document_ai_keyword_analysis"
    v-show="previewState || mode === 'edit'"
    v-if="!(data && data.keyword_number_1 === true)">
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
        v-if="!loading">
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
                :data="keywordSuggestions"
                :competitors="competitors"
                :mode="'advanced'"
                @suggestion-status-change="suggetionChanged" />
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
            :mode="'basic'"
            :data="selectedSuggestions"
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
            :disabled="keywordPlacementSuggestionsLoading"
            v-if="showAlert">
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
          <DocumentKeywordPlacementSuggestion
            v-for="(suggestion, index) in keywordPlacementSuggestions"
            :data="data!.keyword_suggestions"
            :suggestion="suggestion"
            :loading="keywordPlacementSuggestionsLoading"
            :mode="mode"
            :key="index" />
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
  LucideInfo,
  LucideLoader2,
  LucideMoveDiagonal,
  LucideTextSelect
} from 'lucide-vue-next'
import { useDocumentStore } from '~/store/document'

const { recalculatePlacements } = useDocumentStore()

const props = defineProps<{
  data: DocumentKeywordAnalysis | null
  loading: boolean
  mode: string
}>()

const route = useRoute()
const document_id = route.params.id as string

const competitors = ref<Competitor[]>([])

const keywordSuggestions = ref<KeywordData[]>([])
const keywordPlacementSuggestions = ref<KeywordPacementHeading[]>([])

const showAlert = ref(false)

const previewState = ref(false)

watch(
  props,
  async (newProps, oldProps) => {
    if (newProps.data && newProps.data.display) {
      previewState.value = newProps.data.display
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
  showAlert.value = true
  keywordSuggestions.value = keywordSuggestions.value.map((item) => {
    if (suggestion.keyword == item.keyword) {
      item.suggested = status
    }
    return item
  })
}

const keywordPlacementSuggestionsLoading = ref(false)
const recalculate = async () => {
  keywordPlacementSuggestionsLoading.value = true

  const recalculateData = await recalculatePlacements(document_id)
  keywordPlacementSuggestions.value = []
  keywordPlacementSuggestions.value = recalculateData
  keywordPlacementSuggestionsLoading.value = false
}

const loadingTable = ref(false)
const sheetOpen = (openState: boolean) => {
  if (openState === false) {
    loadingTable.value = true

    // Fake loading state
    setTimeout(() => {
      loadingTable.value = false
    }, 2000) // 3000 milliseconds = 3 seconds
  }
}
</script>

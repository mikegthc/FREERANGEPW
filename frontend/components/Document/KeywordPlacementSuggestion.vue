<template>
  <div>
    <Collapsible
      v-model:open="isAccordionOpen"
      v-if="hasSuggestions">
      <CollapsibleTrigger class="flex gap-3 mb-1 text-sm items-center">
        <LucideChevronDown
          v-if="isAccordionOpen"
          class="color-icon"
          :stroke-width="1"
          :size="16" />
        <LucideChevronRight
          v-else
          class="color-icon"
          :stroke-width="1"
          :size="16" />
        <span
          class="uppercase font-medium"
          :class="{
            'color-text-success': suggestion.type === 'H1',
            'color-text-warning': suggestion.type === 'H2',
            'color-text-info': suggestion.type === 'H3',
            'color-text-disabled': suggestion.type === 'H4'
          }">
          {{ suggestion.type }}
        </span>
        <span class="text-left">{{ suggestion.text }}</span>
      </CollapsibleTrigger>
      <CollapsibleContent class="text-xs">
        <div class="flex flex-wrap gap-y-1 gap-x-2 px-6 items-center">
          <div
            class="px-2 py-1 rounded-full relative"
            :class="{
              'color-bg-magic-muted': suggestion_word.manual != true,
              'color-bg-info-muted': suggestion_word.manual === true
            }"
            v-for="(suggestion_word, index) in suggestions"
            :key="suggestion_word.keyword_id">
            <div
              class="flex gap-1 items-center"
              :class="{ invisible: props.loading }">
              {{ suggestion_word.suggestion }} ({{
                formatNumber(suggestion_word.number)
              }})
              <LucideX
                class="cursor-pointer"
                @click="
                  removeSuggestionItem(suggestion_word.placement_id, true)
                "
                :size="12"
                v-if="mode === 'edit'" />
            </div>
            <div
              v-if="props.loading"
              class="absolute left-0 top-0 h-full w-full flex items-center p-3 color-bg-elevated rounded-full">
              <Skeleton class="color-text w-full h-2" />
            </div>
          </div>
          <div
            class="px-2 py-1 flex gap-1 items-center rounded-full color-bg-info-muted"
            v-for="(suggestion_word, index) in manualSuggestions"
            :key="index">
            {{ suggestion_word.suggestion }} ({{
              formatNumber(suggestion_word.number)
            }})
            <LucideX
              class="cursor-pointer"
              @click="removeSuggestionItem(suggestion_word.placement_id, false)"
              :size="12"
              v-if="mode === 'edit'" />
          </div>
          <DocumentKeywordPlacementSuggestionCombobox
            :data="computedAvailableKeywords"
            :heading-id="suggestion.heading_id"
            @updateItems="updateItems"
            v-if="mode === 'edit'" />
        </div>
      </CollapsibleContent>
    </Collapsible>

    <div
      v-else
      class="flex gap-3 mb-1 text-sm">
      <span class="w-3"></span>
      <span
        class="uppercase"
        :class="{
          'color-text-success': suggestion.type === 'H1',
          'color-text-warning': suggestion.type === 'H2',
          'color-text-info': suggestion.type === 'H3',
          'color-text-disabled': suggestion.type === 'H4'
        }">
        {{ suggestion.type }}
      </span>
      <span>{{ suggestion.text }}</span>
    </div>
  </div>
</template>

<script lang="ts" setup>
import { LucideChevronDown, LucideChevronRight, LucideX } from 'lucide-vue-next'
import { formatNumber } from '~/utils/numberFormatter'

const props = defineProps<{
  data: KeywordSuggestion
  suggestion: KeywordPacementHeading
  mode: string
  loading: boolean
}>()

const mode = computed(() => props.mode)

const isAccordionOpen = ref(true)

const suggestions = ref<KeywordPacementHeadingSuggestion[]>([])

const manualSuggestions = ref<KeywordPacementHeadingSuggestion[]>([])

const route = useRoute()
const document_id = route.params.id

const computedAvailableKeywords = computed(() => {
  const toRemove: KeywordPacementHeadingSuggestion[] = [
    ...suggestions.value,
    ...manualSuggestions.value
  ]

  return props.data!.data.filter(
    (item1) => !toRemove.some((item2) => item1.keyword === item2.suggestion)
  )
})

onMounted(() => {
  suggestions.value = props.suggestion.suggestions
})

const hasSuggestions = computed(
  () => props.suggestion.suggestions && props.suggestion.suggestions.length > 0
)

const updateItems = (
  manualSuggestionsData: KeywordPacementHeadingSuggestion[]
) => {
  manualSuggestions.value = manualSuggestionsData
}

const removeSuggestionItem = async (
  placement_id: number,
  isRealList: boolean
) => {
  if (isRealList) {
    suggestions.value = suggestions.value.filter(
      (item) => item.placement_id != placement_id
    )
  } else {
    manualSuggestions.value = manualSuggestions.value.filter(
      (item) => item.placement_id != placement_id
    )
  }

  const data: any = await $fetch(
    `/api/documents/keyword_placements/${placement_id}`,
    {
      method: 'DELETE',
      headers: { 'Content-Type': 'application/json' }
    }
  )
}
</script>

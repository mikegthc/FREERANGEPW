<template>
  <Popover v-model:open="isComboOpen">
    <PopoverTrigger as-child tabindex="-1">
      <Button
        variant="ghost"
        class="px-0 py-0 h-4"
        aria-label="Add keyword">
        <LucidePlusCircle
          :stroke-width="2"
          :size="16" />
      </Button>
    </PopoverTrigger>
    <PopoverContent class="w-[300px] p-0">
      <Command>
        <CommandInput placeholder="Search keyword..." />
        <CommandEmpty>No keyword found.</CommandEmpty>
        <CommandList>
          <CommandGroup>
            <CommandItem
              v-for="(kws, index) in data"
              :key="kws.id"
              :value="kws.keyword">
              <div class="flex gap-2 w-full">
                <Checkbox
                  :id="`kws${index}`"
                  :model-value="pendingKeywordIds.includes(kws.id)"
                  @update:modelValue="togglePendingKeyword($event, kws.id)" />
                <label :for="`kws${index}`">{{ kws.keyword }}</label>
                <label
                  :for="`kws${index}`"
                  class="ml-auto">
                  {{ kws.volume }}
                </label>
              </div>
            </CommandItem>
          </CommandGroup>
        </CommandList>
      </Command>
      <div
        v-if="hasPendingSelection"
        class="border-t p-2">
        <Button
          class="w-full"
          size="sm"
          :disabled="isSubmitting"
          @click="applySelectedKeywords">
          {{
            isSubmitting
              ? 'Adding…'
              : `Add ${pendingKeywordIds.length} ${
                  pendingKeywordIds.length === 1 ? 'keyword' : 'keywords'
                }`
          }}
        </Button>
      </div>
    </PopoverContent>
  </Popover>
</template>

<script lang="ts" setup>
import { LucidePlusCircle } from 'lucide-vue-next'

const props = defineProps<{
  data: KeywordData[]
  headingId: number
}>()

const keywordsAdded = ref([])
const isComboOpen = ref(false)
const selectedKeywords = ref<KeywordPacementHeadingSuggestion[]>([])
const pendingKeywordIds = ref<number[]>([])
const isSubmitting = ref(false)
const hasPendingSelection = computed(() => pendingKeywordIds.value.length > 0)

const emit = defineEmits(['updateItems'])

const route = useRoute()
const document_id = route.params.id

watch(isComboOpen, async () => {
  selectedKeywords.value = []
  pendingKeywordIds.value = []
})

type CheckedState = boolean | 'indeterminate'

const togglePendingKeyword = (state: CheckedState, keywordId: number) => {
  if (state === true) {
    if (!pendingKeywordIds.value.includes(keywordId)) {
      pendingKeywordIds.value = [...pendingKeywordIds.value, keywordId]
    }
  } else if (state === false) {
    pendingKeywordIds.value = pendingKeywordIds.value.filter(
      (id) => id !== keywordId
    )
  }
}

const applySelectedKeywords = async () => {
  if (!hasPendingSelection.value || isSubmitting.value) {
    return
  }

  isSubmitting.value = true
  try {
    const keywordsToAdd = props.data.filter((keyword) =>
      pendingKeywordIds.value.includes(keyword.id)
    )

    for (const keywordData of keywordsToAdd) {
      await handleChange(true, keywordData)
    }
    emit('updateItems', selectedKeywords.value)
    pendingKeywordIds.value = []
    isComboOpen.value = false
  } finally {
    isSubmitting.value = false
  }
}

const handleChange = async (state: boolean, keywordData: KeywordData) => {
  if (state) {
    const body = {
      heading_id: props.headingId,
      keyword_data_id: keywordData.id,
      manual: true,
      placement_id: ''
    }

    const data: any = await $fetch(
      `/api/documents/${document_id}/keyword_placements`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: body
      }
    )

    selectedKeywords.value.push({
      suggestion: keywordData.keyword,
      number: keywordData.volume,
      placement_id: data.placement_id,
      keyword_id: keywordData.id,
      manual: true
    })
  } else {
    selectedKeywords.value = selectedKeywords.value.filter(
      (e) => e.suggestion != keywordData.keyword
    )
  }
}
</script>

<style lang="scss" scoped></style>

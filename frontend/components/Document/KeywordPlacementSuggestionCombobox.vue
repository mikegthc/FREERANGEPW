<template>
  <Popover v-model:open="isComboOpen">
    <PopoverTrigger as-child>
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
                  @update:modelValue="handleChange($event, kws)" />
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

const emit = defineEmits(['updateItems'])

const route = useRoute()
const document_id = route.params.id

watch(isComboOpen, async (newState, oldState) => {
  selectedKeywords.value = []
})

const handleChange = async (state: boolean, keywordData: KeywordData) => {
  console.log('change')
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
  emit('updateItems', selectedKeywords.value)
}
</script>

<style lang="scss" scoped></style>

<template>
  <div v-if="advancedMode">
    <div class="flex gap-2 items-center py-2">
      <div class="flex gap-3 w-full">
        <div class="flex gap-2">
          <div class="relative w-64 max-w-sm items-center">
            <Input
              class="max-w-sm pl-10"
              placeholder="Search..."
              aria-label="Search"
              :model-value="keywordFilterValue"
              @update:model-value="handleKeywordFilter($event as string)" />
            <span
              class="absolute start-0 inset-y-0 flex items-center justify-center px-2">
              <LucideSearch
                :stroke-width="1"
                class="size-6 text-muted-foreground" />
            </span>
          </div>
          <div class="relative min-w-32 max-w-sm items-center">
            <DocumentDataTableFilterScore
              @applyFilter="handleApplyFilter($event, 'score')" />
          </div>
          <div class="relative min-w-32 max-w-sm items-center">
            <DocumentDataTableFilterIntent
              @applyFilter="handleApplyFilter($event, 'intents')" />
          </div>
          <div class="relative min-w-32 max-w-sm items-center">
            <DocumentDataTableFilterKD
              @applyFilter="handleApplyFilter($event, 'kd')" />
          </div>
          <div class="relative min-w-32 max-w-sm items-center">
            <DocumentDataTableFilterVolume
              @applyFilter="handleApplyFilter($event, 'volume')" />
          </div>
        </div>
      </div>
    </div>
    <div class="flex justify-between items-center border-b w-full mt-2">
      <div class="flex items-center color-text-muted">
        <button
          :class="[
            'px-3 py-3 text-sm transition-colors relative border-b-2',
            isAllKeywordsActive
              ? ' border-blue-600 text-blue-600 '
              : 'border-transparent text-muted-foreground hover:text-foreground'
          ]"
          @click="handleAllKeywordsClick">
          All Keywords:
          <Badge
            :variant="'secondary'"
            :class="[
              isAllKeywordsActive
                ? 'bg-blue-50 text-blue-600 border-blue-200'
                : ''
            ]">
            {{ totalKeywords }}
          </Badge>
        </button>
        <button
          :class="[
            'px-3 py-3 text-sm transition-colors relative border-b-2',
            isSuggestedKeywordsActive
              ? 'border-blue-600 text-blue-600 '
              : 'border-transparent text-muted-foreground hover:text-foreground'
          ]"
          @click="handleSuggestedKeywordsClick">
          Keywords on the brief:
          <Badge
            :variant="'secondary'"
            :class="[
              isSuggestedKeywordsActive
                ? 'text-blue-600'
                : 'text-muted-foreground'
            ]">
            {{ totalSuggestedKeywords }}
          </Badge>
        </button>
      </div>
      <div class="flex gap-3 items-center">
        <DropdownMenu>
          <DropdownMenuTrigger>
            <Button
              variant="ghost"
              class="gap-2 h-8 px-3 py-3">
              <LucideFileDown class="w-4 h-4" />
              Export
            </Button>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end">
            <DropdownMenuItem @click="handleExportKeywords('suggested')">
              Export keywords on the brief (.csv)
            </DropdownMenuItem>
            <DropdownMenuItem @click="handleExportKeywords('all')">
              Export all keywords (.csv)
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
        <DocumentAddKeywordDialog
          :briefId="briefId"
          @keywordsToAdd="handleKeywordsToAdd" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { LucideFileDown, LucideSearch } from 'lucide-vue-next'
import DocumentDataTableFilterScore from './DataTable/Filter/Score.vue'
import DocumentDataTableFilterIntent from './DataTable/Filter/Intent.vue'
import DocumentDataTableFilterKD from './DataTable/Filter/KD.vue'
import DocumentDataTableFilterVolume from './DataTable/Filter/Volume.vue'
import DocumentAddKeywordDialog from './AddKeywordDialog.vue'

const props = defineProps<{
  table: any
  advancedMode: boolean
  briefId?: string | number
  totalKeywords: number
  totalSuggestedKeywords: number
}>()

const emit = defineEmits<{
  applyFilter: [value: any[] | string, columnId: string]
  exportKeywords: [type: 'all' | 'suggested']
  newKeywordsAdded: [keywords: any[]]
  keywordsToAdd: [keywords: string[]]
}>()

// Check the current filter state for the 'keyword' column
const keywordFilterValue = computed(() => {
  const filter = props.table
    .getState()
    .columnFilters.find((f: any) => f.id === 'keyword')
  return (filter?.value as string) || ''
})

// Check the current filter state for the 'suggested' column
const suggestedFilterValue = computed(() => {
  const filter = props.table
    .getState()
    .columnFilters.find((f: any) => f.id === 'suggested')
  return filter?.value || []
})

const isAllKeywordsActive = computed(() => {
  // Active when filter is empty or doesn't include 'B'
  return (
    suggestedFilterValue.value.length === 0 ||
    !suggestedFilterValue.value.includes('B')
  )
})

const isSuggestedKeywordsActive = computed(() => {
  // Active when filter includes 'B'
  return suggestedFilterValue.value.includes('B')
})

const handleApplyFilter = (value: any[], columnId: string) => {
  emit('applyFilter', value, columnId)
}

const handleKeywordFilter = (value: string) => {
  emit('applyFilter', value, 'keyword')
}

const handleExportKeywords = (type: 'all' | 'suggested') => {
  emit('exportKeywords', type)
}

const handleKeywordsToAdd = (keywords: string[]) => {
  emit('keywordsToAdd', keywords)
}

const handleAllKeywordsClick = () => {
  // Clear the suggested filter to show all keywords
  handleApplyFilter([], 'suggested')
}

const handleSuggestedKeywordsClick = () => {
  // Apply filter for keywords on the brief (B = suggested = true)
  handleApplyFilter(['B'], 'suggested')
}
</script>

<style scoped></style>

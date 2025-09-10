<template>
  <div class="flex flex-col h-full">
    <div
      class="flex p-4 items-center gap-2 self-stretch border-b border-zinc-200">
      <LucideTextSelect class="w-4 h-4" />
      <span class="text-sm font-semibold flex-1">Keywords</span>
      <Button
        :variant="'outline'"
        class="ml-auto text-xs px-2 py-2 h-8 color-text-muted">
        Open Keyword Analysis
      </Button>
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
          :class="getNumberColorClasses('h2')">
          6/5
        </div>
        <div class="flex justify-between items-center flex-1">
          <div>{{ 'kfz versichjerung e auto' }}</div>
        </div>
      </div>

      <div
        class="flex pt-4 pb-2 items-center gap-2 self-stretch text-xs text-zinc-500">
        Suggested Keywords
      </div>

      <div
        class="flex p-2 items-center gap-3 self-stretch border-b border-zinc-200 border-dashed"
        v-for="suggestion in keywords">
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
  LucideTextSelect,
  LucideX
} from 'lucide-vue-next'
import { useContentStore } from '~/store/content'

const emit = defineEmits(['onClose'])

const { keywordsAnalysis } = useContentStore()

const keywords = computed(() => {
  return keywordsAnalysis?.keyword_suggestions.data.map((item) => {
    return {
      ...item,
      count: countKeywordsEditor(item.keyword),
      average: getAvarageCompetitors(item.values)
    }
  })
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
  console.log(Math.round(values.reduce((a, b) => a + b) / values.length))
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
    console.log(ratio, count, average)
    return 'text-emerald-700 border-green-200 bg-green-50' + ' ' + ratio
  } else if (ratio < 0.4) {
    return 'border-zinc-200 bg-zinc-50'
  } else {
    return 'text-yellow-700 border-yellow-200 bg-yellow-50'
  }
}
</script>

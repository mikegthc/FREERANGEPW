<template>
  <div class="flex flex-col h-full">
    <div
      class="flex p-4 items-center gap-2 self-stretch border-b border-zinc-200">
      <LucideHeading1 class="w-4 h-4" />
      <span class="text-sm font-semibold flex-1">Headlines</span>
      <button
        @click="emit('onClose')"
        class="px-2">
        <LucideX class="w-4 h-4" />
      </button>
    </div>
    <div class="flex p-4 flex-col items-start self-stretch overflow-auto">
      <div
        class="flex p-1.5 flex-col items-start self-stretch border border-b-zinc-200"
        v-for="headings in keywordsAnalysis?.keyword_placement_suggestions">
        <div class="flex items-start gap-1 self-stretch">
          <div class="flex items-start gap-2 flex-1">
            <div
              class="flex w-7 h-7 flex-col justify-center gap-1 rounded-sm uppercase text-center text-xs"
              :class="getHeadingColorClasses(headings.type)">
              {{ headings.type }}
            </div>
            <div class="flex-1 text-sm">
              <span class="font-semibold">{{ headings.text }}</span>
              <span class="hidden">Bis zu 10 Prozent Nachlass</span>
            </div>
          </div>
        </div>
        <div class="flex flex-col items-start self-stretch pl-9">
          <div class="flex px-0 pt-1 pb-2 items-center gap-0.5 self-stretch">
            Suggested keywords
          </div>
          <div
            class="flex pb-2 items-center content-center gap-1 self-stretch flex-wrap">
            <div
              class="flex px-2 py-1 items-center gap-1 rounded-xl"
              v-for="suggestion in headings.suggestions"
              :class="suggestion.manual ? 'bg-green-50' : 'bg-zinc-100'">
              <span class="text-xs">{{ suggestion.suggestion }}</span>
              <LucideCopy
                :stroke-width="1"
                @click="copyToClipboard(suggestion.suggestion)"
                class="w-3 h-3 cursor-pointer text-gray-500" />
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script lang="ts" setup>
import { LucideCopy, LucideHeading1, LucideX } from 'lucide-vue-next'
import { useContentStore } from '~/store/content'

const emit = defineEmits(['onClose'])

const { keywordsAnalysis } = useContentStore()

const copyToClipboard = (text: string) => {
  navigator.clipboard.writeText(text)
}

const getHeadingColorClasses = (type: string) => {
  const headingLevel = type.substring(1, 2)

  switch (headingLevel) {
    case '1':
      return 'text-emerald-700 border-green-200 bg-green-50'
      break
    case '2':
      return 'text-yellow-700 border-yellow-200 bg-yellow-50'
      break
    case '3':
      return 'text-blue-600 border-blue-200 bg-blue-50'
      break
    default:
      return 'border-zinc-200 bg-zinc-50'
  }
}
</script>

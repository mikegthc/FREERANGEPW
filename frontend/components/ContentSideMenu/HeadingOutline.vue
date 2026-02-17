<template>
  <div>
    <div
      v-if="isLoading"
      class="flex items-center gap-2 p-2 text-xs text-zinc-500">
      <LucideLoader class="w-4 h-4 animate-spin" />
      Loading heading suggestions...
    </div>

    <div
      v-else-if="isRefreshing"
      class="flex items-center gap-2 p-2 text-xs text-zinc-500">
      <LucideLoader class="w-4 h-4 animate-spin" />
      Refreshing heading suggestions...
    </div>

    <template v-else>
      <div
        v-for="headings in keywordsAnalysis?.keyword_placement_suggestions"
        class="flex p-1.5 flex-col items-start self-stretch border-b border-b-zinc-200">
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
          <div
            class="flex px-0 pt-1 pb-2 items-center gap-0.5 self-stretch text-xs color-text-muted">
            Suggested keywords
            <Popover>
              <PopoverTrigger as-child>
                <button
                  class="flex items-center cursor-pointer text-muted-foreground hover:text-foreground transition-colors"
                  aria-label="Keywords info">
                  <LucideInfo class="w-3.5 h-3.5" />
                </button>
              </PopoverTrigger>
              <PopoverContent
                :side="'top'"
                class="p-3 w-80 text-xs text-muted-foreground">
                <p class="text-xs m-0">
                  Keywords pulled from the AI SEO brief and approved by your SEO
                  manager. If no brief is approved, we auto-select the
                  top-scoring keywords.
                </p>
              </PopoverContent>
            </Popover>
            :
          </div>
          <div
            class="flex pb-2 items-center content-center gap-1 self-stretch flex-wrap">
            <div
              v-for="suggestion in headings.suggestions"
              class="flex px-2 py-1 items-center gap-1 rounded-xl"
              :class="suggestion.manual ? 'bg-green-50' : 'color-bg-elevated'">
              <span class="text-xs">{{ suggestion.suggestion }}</span>
              <TooltipProvider>
                <Tooltip>
                  <TooltipTrigger as-child>
                    <button
                      @click="copyToClipboard(suggestion.suggestion)"
                      class="w-3 h-3 cursor-pointer text-gray-500"
                      aria-label="Copy to clipboard">
                      <LucideCopy
                        :stroke-width="1"
                        class="w-3 h-3 cursor-pointer text-gray-500" />
                    </button>
                  </TooltipTrigger>
                  <TooltipContent>Copy to clipboard</TooltipContent>
                </Tooltip>
              </TooltipProvider>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

<script lang="ts" setup>
import { computed, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { LucideCopy, LucideInbox, LucideInfo, LucideLoader } from 'lucide-vue-next'
import { useContentStore } from '~/store/content'

const contentStore = useContentStore()
const { keywordsAnalysis } = storeToRefs(contentStore)

const hasLoadedOnce = ref(false)
watch(
  keywordsAnalysis,
  (v) => {
    if (v) hasLoadedOnce.value = true
  },
  { immediate: true }
)

const isLoading = computed(() => !hasLoadedOnce.value && !keywordsAnalysis.value)
const isRefreshing = computed(() => hasLoadedOnce.value && !keywordsAnalysis.value)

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
      return 'color-border color-bg-subtle'
  }
}
</script>

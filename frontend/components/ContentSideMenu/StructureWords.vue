<template>
  <Accordion
    type="single"
    collapsible
    v-model="openValue"
    class="w-full border-0">
    <AccordionItem
      value="words"
      class="border-0 border-b rounded-none">
      <AccordionTrigger class="hover:no-underline py-3">
        <div class="flex items-center justify-start gap-2">
          <div class="w-4 h-4">
            <LucideCheck
              class="w-4 h-4 color-icon-success"
              v-if="unsolvedIssueCount === 0" />
            <LucideTriangleAlert
              class="w-4 h-4 color-icon-warning"
              v-else />
          </div>
          <div class="flex flex-col text-sm items-start">
            <div class="font-semibold">Words</div>
            <div
              class="font-normal color-text-success"
              v-if="unsolvedIssueCount === 0">
              Good
            </div>
            <div
              class="font-normal color-text-warning"
              v-else>
              {{ unsolvedIssueCount }} issue{{
                unsolvedIssueCount > 1 ? 's' : ''
              }}
              found
            </div>
          </div>
        </div>
      </AccordionTrigger>
      <AccordionContent class="border-t-0 py-3">
        <div class="flex flex-col gap-2">
          <div class="flex gap-2">
            <div class="pt-1 shrink-0">
              <LucideCheck
                class="w-4 h-4 color-icon-success"
                v-if="wordsIssues.word_count_in_range" />
              <LucideTriangleAlert
                class="w-4 h-4 color-icon-warning"
                v-else />
            </div>
            <div class="text-sm flex-1 color-text-muted">
              Current total word count is {{ wordCount }}
              <br />
              Suggested: {{ Math.round(suggestedWordCountMin) }} -
              {{ Math.round(suggestedWordCountMax) }} words
            </div>
          </div>
          <div class="flex gap-2">
            <div class="pt-1 shrink-0">
              <LucideCheck
                class="w-4 h-4 color-icon-success"
                v-if="wordsIssues.headings_word_count_in_range" />
              <LucideTriangleAlert
                class="w-4 h-4 color-icon-warning"
                v-else />
            </div>
            <div class="text-sm flex-1 color-text-muted">
              Current word count of the headings is
              {{ Math.round(headingWordCount) }}
              <br />
              Suggested: {{ Math.round(suggestedHeadingWordCountMin) }} -
              {{ Math.round(suggestedHeadingWordCountMax) }}
            </div>
          </div>
        </div>
      </AccordionContent>
    </AccordionItem>
  </Accordion>
</template>

<script setup lang="ts">
import { LucideCheck, LucideTriangleAlert } from 'lucide-vue-next'
import { storeToRefs } from 'pinia'
import { useSeoStructureStore } from '~/store/seoStructure'

const seoStructureStore = useSeoStructureStore()

// Get data from store
const {
  wordsIssues,
  wordCount,
  suggestedWordCountMin,
  suggestedWordCountMax,
  headingWordCount,
  suggestedHeadingWordCountMin,
  suggestedHeadingWordCountMax
} = storeToRefs(seoStructureStore)

const unsolvedIssueCount = computed(
  () =>
    Object.values(wordsIssues.value).filter((issue: any) => issue === false)
      .length
)

const openValue = ref<string | undefined>(
  unsolvedIssueCount.value > 0 ? 'words' : undefined
)
</script>

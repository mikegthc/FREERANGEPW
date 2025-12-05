<template>
  <Accordion
    type="single"
    collapsible
    v-model="openValue"
    class="w-full border-0">
    <AccordionItem value="headlines">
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
            <div class="font-semibold">Headlines</div>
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
                v-if="headlinesIssues.one_h1" />
              <LucideTriangleAlert
                class="w-4 h-4 color-icon-warning"
                v-else />
            </div>
            <div class="text-sm flex-1 color-text-muted">
              Exactly one H1 should be present in content.
            </div>
          </div>
          <div class="flex gap-2">
            <div class="pt-1 shrink-0">
              <LucideCheck
                class="w-4 h-4 color-icon-success"
                v-if="headlinesIssues.primary_keyword_in_h1" />
              <LucideTriangleAlert
                class="w-4 h-4 color-icon-warning"
                v-else />
            </div>
            <div class="text-sm flex-1 color-text-muted">
              {{
                headlinesIssues.suggested_keywords_exist_on_h1
                  ? 'Primary keyword should be present in H1. However broad match also could work'
                  : 'Primary Keyword should be present in H1'
              }}
            </div>
          </div>
          <div class="flex gap-2">
            <div class="pt-1 shrink-0">
              <LucideCheck
                class="w-4 h-4 color-icon-success"
                v-if="headlinesIssues.different_h1" />
              <LucideTriangleAlert
                class="w-4 h-4 color-icon-warning"
                v-else />
            </div>
            <div class="text-sm flex-1 color-text-muted">
              H1 heading should be different from the meta title
            </div>
          </div>
          <div class="flex gap-2">
            <div class="pt-1 shrink-0">
              <LucideCheck
                class="w-4 h-4 color-icon-success"
                v-if="headlinesIssues.h1_length" />
              <LucideTriangleAlert
                class="w-4 h-4 color-icon-warning"
                v-else />
            </div>
            <div class="text-sm flex-1 color-text-muted">
              Current H1 length is {{ h1Length ?? 0 }} char(s). Suggested is
              less than 60 char(s)
            </div>
          </div>
          <div class="flex gap-2">
            <div class="pt-1 shrink-0">
              <LucideCheck
                class="w-4 h-4 color-icon-success"
                v-if="headlinesIssues.question_in_headlines" />
              <LucideTriangleAlert
                class="w-4 h-4 color-icon-warning"
                v-else />
            </div>
            <div class="text-sm flex-1 color-text-muted">
              At least one question should be present in H2-H6 headings
            </div>
          </div>
          <div class="flex gap-2">
            <div class="pt-1 shrink-0">
              <LucideCheck
                class="w-4 h-4 color-icon-success"
                v-if="headlinesIssues.focus_keywords_in_headings" />
              <LucideTriangleAlert
                class="w-4 h-4 color-icon-warning"
                v-else />
            </div>
            <div class="text-sm flex-1 color-text-muted">
              Focus/Related keywords should be present in H2-H6 headings
            </div>
          </div>
          <div class="flex gap-2">
            <div class="pt-1 shrink-0">
              <LucideCheck
                class="w-4 h-4 color-icon-success"
                v-if="headlinesIssues.number_of_headlines" />
              <LucideTriangleAlert
                class="w-4 h-4 color-icon-warning"
                v-else />
            </div>
            <div class="text-sm flex-1 color-text-muted">
              Current number of headings is {{ headerCount }}. Suggested is
              {{ suggestedHeadlineCountMin }} - {{ suggestedHeadlineCountMax }}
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
  headlinesIssues,
  h1Length,
  headerCount,
  suggestedHeadlineCountMin,
  suggestedHeadlineCountMax
} = storeToRefs(seoStructureStore)

const unsolvedIssueCount = computed(
  () =>
    Object.values({
      ...headlinesIssues.value,
      suggested_keywords_exist_on_h1: undefined
    }).filter((issue) => issue === false).length
)

const openValue = ref<string | undefined>(
  unsolvedIssueCount.value > 0 ? 'headlines' : undefined
)
</script>

<template>
  <Accordion
    type="single"
    collapsible
    v-model="openValue"
    class="w-full border-0">
    <AccordionItem
      value="title"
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
            <div class="font-semibold">Title</div>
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
                v-if="titleIssues.primary_keyword_exist" />
              <LucideTriangleAlert
                class="w-4 h-4 color-icon-warning"
                v-else />
            </div>
            <div class="text-sm flex-1 color-text-muted">
              {{
                !titleIssues.primary_keyword_exist &&
                titleIssues.suggested_keyword_exist
                  ? 'Primary keyword should be present in the meta title and but at least one suggested keyword is present in the meta title'
                  : 'Primary keyword should be present in the meta title'
              }}
            </div>
          </div>
          <div class="flex gap-2">
            <div class="pt-1 shrink-0">
              <LucideCheck
                class="w-4 h-4 color-icon-success"
                v-if="titleIssues.title_length" />
              <LucideTriangleAlert
                class="w-4 h-4 color-icon-warning"
                v-else />
            </div>
            <div class="text-sm flex-1 color-text-muted">
              Current meta title length is
              {{ metaTitleLength }}
              char(s).
              <br />
              Suggested:
              {{ SUGGESTED_TITLE_LENGTH[0] }} -
              {{ SUGGESTED_TITLE_LENGTH[1] }} char(s)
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
const { titleIssues, metaTitleLength } = storeToRefs(seoStructureStore)
const SUGGESTED_TITLE_LENGTH = seoStructureStore.SUGGESTED_TITLE_LENGTH

const unsolvedIssueCount = computed(
  () =>
    Object.values({
      ...titleIssues.value,
      suggested_keyword_exist: undefined
    }).filter((issue) => issue === false).length
)

const openValue = ref<string | undefined>(
  unsolvedIssueCount.value > 0 ? 'title' : undefined
)
</script>

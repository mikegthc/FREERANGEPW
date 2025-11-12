<template>
  <Accordion
    type="single"
    collapsible
    v-model="openValue"
    class="w-full border-0">
    <AccordionItem value="meta-description">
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
            <div class="font-semibold">Meta Description</div>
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
                v-if="metaDescriptionIssues.primary_keyword_exist" />
              <LucideTriangleAlert
                class="w-4 h-4 color-icon-warning"
                v-else />
            </div>
            <div class="text-sm flex-1 color-text-muted">
              Focus/Related keyword(s) should be present in the meta description
            </div>
          </div>
          <div class="flex gap-2">
            <div class="pt-1 shrink-0">
              <LucideCheck
                class="w-4 h-4 color-icon-success"
                v-if="metaDescriptionIssues.meta_description_length" />
              <LucideTriangleAlert
                class="w-4 h-4 color-icon-warning"
                v-else />
            </div>
            <div class="text-sm flex-1 color-text-muted">
              Current meta description length is
              {{ metaDescriptionLength }}
              char(s).
              <br />
              Suggested:
              {{ SUGGESTED_META_DESCRIPTION_LENGTH[0] }} -
              {{ SUGGESTED_META_DESCRIPTION_LENGTH[1] }} char(s)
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
const { metaDescriptionIssues, metaDescriptionLength } =
  storeToRefs(seoStructureStore)
const SUGGESTED_META_DESCRIPTION_LENGTH =
  seoStructureStore.SUGGESTED_META_DESCRIPTION_LENGTH

const unsolvedIssueCount = computed(
  () =>
    Object.values(metaDescriptionIssues.value).filter(
      (issue) => issue === false
    ).length
)

const openValue = ref<string | undefined>(undefined)

watchEffect(() => {
  openValue.value =
    unsolvedIssueCount.value > 0 ? 'meta-description' : undefined
})
</script>

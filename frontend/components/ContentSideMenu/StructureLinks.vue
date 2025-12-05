<template>
  <Accordion
    type="single"
    v-model="openValue"
    class="w-full border-0">
    <AccordionItem value="links">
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
            <div class="font-semibold">Links</div>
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
                v-if="linksIssues.internal_link_count" />
              <LucideTriangleAlert
                class="w-4 h-4 color-icon-warning"
                v-else />
            </div>
            <div class="text-sm flex-1 color-text-muted">
              Current internal link count is {{ internalLinkCount }}
              <br />
              Suggested: {{ suggestedInternalLinkMinCount }} -
              {{ suggestedInternalLinkMaxCount }}
            </div>
          </div>
          <div class="flex gap-2">
            <div class="pt-1 shrink-0">
              <LucideCheck
                class="w-4 h-4 color-icon-success"
                v-if="linksIssues.external_link_count" />
              <LucideTriangleAlert
                class="w-4 h-4 color-icon-warning"
                v-else />
            </div>
            <div class="text-sm flex-1 color-text-muted">
              Current external link count is {{ externalLinkCount }}
              <br />
              Suggested: {{ suggestedExternalLinkMinCount }} -
              {{ suggestedExternalLinkMaxCount }}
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
  linksIssues,
  internalLinkCount,
  externalLinkCount,
  suggestedInternalLinkMinCount,
  suggestedInternalLinkMaxCount,
  suggestedExternalLinkMinCount,
  suggestedExternalLinkMaxCount
} = storeToRefs(seoStructureStore)

const unsolvedIssueCount = computed(
  () =>
    Object.values(linksIssues.value).filter((issue: any) => issue === false)
      .length
)

const openValue = ref<string | undefined>(
  unsolvedIssueCount.value > 0 ? 'links' : undefined
)
</script>

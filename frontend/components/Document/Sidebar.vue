<template>
  <div class="flex flex-col gap-2 p-3">
    <div class="text-sm font-medium">Document Structure</div>
    <ul class="text-sm flex flex-col gap-2">
      <li>
        <NuxtLink
          class="flex color-text-muted px-4 py-2 cursor-pointer"
          @click="scrollToAnchor('#document_overview')">
          <LucideMenuSquare
            class="mr-2 flex-shrink-0 flex-grow-0 color-icon"
            :stroke-width="1"
            :size="16" />
          Overview
        </NuxtLink>
      </li>
      <li>
        <Collapsible :defaultOpen="true">
          <div class="flex">
            <CollapsibleTrigger
              class="w-3 flex-shrink-0 flex-grow-0"
              aria-label="Toggle Collapse">
              <LucideChevronDown
                v-if="isOpen"
                class="color-icon"
                :stroke-width="1"
                :size="12" />
              <LucideChevronRight
                v-else
                class="color-icon"
                :stroke-width="1"
                :size="12" />
            </CollapsibleTrigger>

            <NuxtLink
              class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer"
              @click="scrollToAnchor('#document_performance')">
              <LucidePieChart
                class="mr-2 flex-shrink-0 flex-grow-0 color-icon"
                :stroke-width="1"
                :size="16" />
              Performance
            </NuxtLink>
          </div>
          <CollapsibleContent>
            <ul class="pl-10">
              <li>
                <NuxtLink
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer"
                  @click="scrollToAnchor('#document_performance')">
                  <span class="line-clamp-1">Section</span>
                </NuxtLink>
              </li>
              <li>
                <NuxtLink
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer"
                  @click="scrollToAnchor('#document_performance_monthly')">
                  <span class="line-clamp-1">Monthly seo performance</span>
                </NuxtLink>
              </li>
              <li>
                <NuxtLink
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer"
                  @click="scrollToAnchor('#document_performance_insights')">
                  <span class="line-clamp-1">Performance Insights</span>
                </NuxtLink>
              </li>
            </ul>
          </CollapsibleContent>
        </Collapsible>
      </li>
      <li>
        <Collapsible :defaultOpen="true">
          <div class="flex">
            <CollapsibleTrigger
              class="w-3 flex-shrink-0 flex-grow-0"
              aria-label="Toggle Collapse">
              <LucideChevronDown
                v-if="isOpen"
                class="color-icon"
                :stroke-width="1"
                :size="12" />
              <LucideChevronRight
                v-else
                class="color-icon"
                :stroke-width="1"
                :size="12" />
            </CollapsibleTrigger>

            <NuxtLink
              class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer"
              @click="scrollToAnchor('#document_ai_keyword_analysis')">
              <LucideTextSelect
                class="mr-2 flex-shrink-0 flex-grow-0 color-icon"
                :stroke-width="1"
                :size="16" />
              AI Keyword Analysis
            </NuxtLink>
          </div>
          <CollapsibleContent>
            <ul class="pl-10">
              <li>
                <NuxtLink
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer"
                  @click="scrollToAnchor('#document_ai_keyword_analysis')">
                  <span class="line-clamp-1">Section</span>
                </NuxtLink>
              </li>
              <li>
                <NuxtLink
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer"
                  @click="
                    scrollToAnchor('#document_ai_keyword_analysis_suggestions')
                  ">
                  <span class="line-clamp-1">
                    AI Related keyword suggestions
                  </span>
                </NuxtLink>
              </li>
              <li>
                <NuxtLink
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer"
                  @click="
                    scrollToAnchor('#document_ai_keyword_analysis_placements')
                  ">
                  <span class="line-clamp-1">
                    AI keyword placement suggestions
                  </span>
                </NuxtLink>
              </li>
            </ul>
          </CollapsibleContent>
        </Collapsible>
      </li>
      <li>
        <NuxtLink
          class="flex color-text-muted px-4 py-2 cursor-pointer"
          @click="scrollToAnchor('#document_ai_competitor_analysis')">
          <LucideGitCompare
            class="mr-2 flex-shrink-0 flex-grow-0 color-icon"
            :stroke-width="1"
            :size="16" />
          AI Competitor Analysis
        </NuxtLink>
      </li>
      <!-- <li>
        <NuxtLink
          class="flex color-text-muted px-4 py-2 cursor-pointer"
          @click="scrollToAnchor('#document_ai_content_analysis')">
          <LucideLayers
            class="mr-2 flex-shrink-0 flex-grow-0 color-icon"
            :stroke-width="1"
            :size="16" />
          AI Content Analysis
        </NuxtLink>
      </li> -->
      <li>
        <Collapsible :defaultOpen="true">
          <div class="flex">
            <CollapsibleTrigger
              class="w-3 flex-shrink-0 flex-grow-0"
              aria-label="Toggle Collapse">
              <LucideChevronDown
                v-if="isOpen"
                class="color-icon"
                :stroke-width="1"
                :size="12" />
              <LucideChevronRight
                v-else
                class="color-icon"
                :stroke-width="1"
                :size="12" />
            </CollapsibleTrigger>

            <NuxtLink
              class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer"
              @click="scrollToAnchor('#document_seo_structure')">
              <LucideShapes
                class="mr-2 flex-shrink-0 flex-grow-0 color-icon"
                :stroke-width="1"
                :size="16" />
              SEO Structure
            </NuxtLink>
          </div>
          <CollapsibleContent>
            <ul class="pl-10">
              <li>
                <NuxtLink
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer"
                  @click="scrollToAnchor('#document_seo_structure')">
                  <span class="line-clamp-1">Section</span>
                </NuxtLink>
              </li>
              <li>
                <NuxtLink
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer"
                  @click="scrollToAnchor('#document_seo_structure_meta')">
                  <span class="line-clamp-1">Meta</span>
                </NuxtLink>
              </li>
              <li>
                <NuxtLink
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer"
                  @click="scrollToAnchor('#document_seo_structure_headlines')">
                  <span class="line-clamp-1">Headlines</span>
                </NuxtLink>
              </li>
              <li v-if="false">
                <NuxtLink
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer"
                  @click="
                    scrollToAnchor('#document_seo_structure_indexability')
                  ">
                  <span class="line-clamp-1">Indexability</span>
                </NuxtLink>
              </li>
              <li>
                <NuxtLink
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer"
                  @click="scrollToAnchor('#document_seo_structure_social')">
                  <span class="line-clamp-1">Social</span>
                </NuxtLink>
              </li>
              <li>
                <NuxtLink
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer"
                  @click="scrollToAnchor('#document_seo_structure_images')">
                  <span class="line-clamp-1">Images</span>
                </NuxtLink>
              </li>
              <li>
                <NuxtLink
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer"
                  @click="scrollToAnchor('#document_seo_structure_links')">
                  <span class="line-clamp-1">Links</span>
                </NuxtLink>
              </li>
            </ul>
          </CollapsibleContent>
        </Collapsible>
      </li>
    </ul>
  </div>
</template>

<script lang="ts" setup>
import {
  LucideChevronDown,
  LucideMenuSquare,
  LucidePieChart,
  LucideShapes,
  LucideLayers,
  LucideGitCompare,
  LucideTextSelect,
  LucideChevronRight
} from 'lucide-vue-next'
const isOpen = ref(false)
const { scrollToAnchor } = useAnchorScroll({
  toAnchor: {
    scrollOptions: {
      behavior: 'smooth',
      offsetTop: -96
    },
    target: undefined!
  }
})
</script>

<style></style>

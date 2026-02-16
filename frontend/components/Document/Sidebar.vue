<template>
  <nav aria-label="Document sections" class="flex flex-col gap-2 px-3 py-5">
    <h2 class="text-sm font-medium">Document Structure</h2>
    <ul class="text-sm flex flex-col gap-2">
      <li>
        <NuxtLink
          href="#document_overview"
          class="flex color-text-muted px-4 py-2 cursor-pointer hover:bg-muted rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
          :aria-current="currentSection === 'document_overview' ? 'location' : undefined"
          @click.prevent="handleNavigate('#document_overview')">
          <LucideMenuSquare
            class="mr-2 flex-shrink-0 flex-grow-0 color-icon"
            :stroke-width="1"
            :size="16" />
          Overview
        </NuxtLink>
      </li>
      <li>
        <Collapsible v-model:open="performanceOpen" :default-open="true">
          <div class="flex">
            <CollapsibleTrigger
              class="w-3 flex-shrink-0 flex-grow-0 hover:bg-muted rounded transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
              :aria-label="`${performanceOpen ? 'Collapse' : 'Expand'} Performance section`">
              <LucideChevronDown
                v-if="performanceOpen"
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
              href="#document_performance"
              class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer hover:bg-muted rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
              :aria-current="currentSection === 'document_performance' ? 'location' : undefined"
              @click.prevent="handleNavigate('#document_performance')">
              <LucidePieChart
                class="mr-2 flex-shrink-0 flex-grow-0 color-icon"
                :stroke-width="1"
                :size="16" />
              Performance
            </NuxtLink>
          </div>
        <CollapsibleContent class="overflow-visible">
            <ul class="pl-10">
              <li>
                <NuxtLink
                  href="#document_performance"
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer hover:bg-muted rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
                  :aria-current="currentSection === 'document_performance' ? 'location' : undefined"
                  @click.prevent="handleNavigate('#document_performance')">
                  <span class="line-clamp-1">Section</span>
                </NuxtLink>
              </li>
              <li>
                <NuxtLink
                  href="#document_performance_monthly"
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer hover:bg-muted rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
                  :aria-current="currentSection === 'document_performance_monthly' ? 'location' : undefined"
                  @click.prevent="handleNavigate('#document_performance_monthly')">
                  <span class="line-clamp-1">Monthly seo performance</span>
                </NuxtLink>
              </li>
              <li>
                <NuxtLink
                  href="#document_performance_insights"
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer hover:bg-muted rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
                  :aria-current="currentSection === 'document_performance_insights' ? 'location' : undefined"
                  @click.prevent="handleNavigate('#document_performance_insights')">
                  <span class="line-clamp-1">Performance Insights</span>
                </NuxtLink>
              </li>
            </ul>
          </CollapsibleContent>
        </Collapsible>
      </li>
      <li>
        <Collapsible v-model:open="keywordOpen" :default-open="true">
          <div class="flex">
            <CollapsibleTrigger
              class="w-3 flex-shrink-0 flex-grow-0 hover:bg-muted rounded transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
              :aria-label="`${keywordOpen ? 'Collapse' : 'Expand'} AI Keyword Analysis section`">
              <LucideChevronDown
                v-if="keywordOpen"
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
              href="#document_ai_keyword_analysis"
              class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer hover:bg-muted rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
              :aria-current="currentSection === 'document_ai_keyword_analysis' ? 'location' : undefined"
              @click.prevent="handleNavigate('#document_ai_keyword_analysis')">
              <LucideTextSelect
                class="mr-2 flex-shrink-0 flex-grow-0 color-icon"
                :stroke-width="1"
                :size="16" />
              AI Keyword Analysis
            </NuxtLink>
          </div>
          <CollapsibleContent class="overflow-visible">
            <ul class="pl-10">
              <li>
                <NuxtLink
                  href="#document_ai_keyword_analysis"
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer hover:bg-muted rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
                  :aria-current="currentSection === 'document_ai_keyword_analysis' ? 'location' : undefined"
                  @click.prevent="handleNavigate('#document_ai_keyword_analysis')">
                  <span class="line-clamp-1">Section</span>
                </NuxtLink>
              </li>
              <li>
                <NuxtLink
                  href="#document_ai_keyword_analysis_suggestions"
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer hover:bg-muted rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
                  :aria-current="currentSection === 'document_ai_keyword_analysis_suggestions' ? 'location' : undefined"
                  @click.prevent="
                    handleNavigate('#document_ai_keyword_analysis_suggestions')
                  ">
                  <span class="line-clamp-1">
                    AI Related keyword suggestions
                  </span>
                </NuxtLink>
              </li>
              <li>
                <NuxtLink
                  href="#document_ai_keyword_analysis_placements"
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer hover:bg-muted rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
                  :aria-current="currentSection === 'document_ai_keyword_analysis_placements' ? 'location' : undefined"
                  @click.prevent="
                    handleNavigate('#document_ai_keyword_analysis_placements')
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
          href="#document_ai_competitor_analysis"
          class="flex color-text-muted px-4 py-2 cursor-pointer hover:bg-muted rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
          :aria-current="currentSection === 'document_ai_competitor_analysis' ? 'location' : undefined"
          @click.prevent="handleNavigate('#document_ai_competitor_analysis')">
          <LucideGitCompare
            class="mr-2 flex-shrink-0 flex-grow-0 color-icon"
            :stroke-width="1"
            :size="16" />
          AI Competitor Analysis
        </NuxtLink>
      </li>
      <!-- <li>
        <NuxtLink
          href="#document_ai_content_analysis"
          class="flex color-text-muted px-4 py-2 cursor-pointer hover:bg-muted rounded-md transition-colors"
          @click.prevent="scrollToAnchor('#document_ai_content_analysis')">
          <LucideLayers
            class="mr-2 flex-shrink-0 flex-grow-0 color-icon"
            :stroke-width="1"
            :size="16" />
          AI Content Analysis
        </NuxtLink>
      </li> -->
      <li>
        <Collapsible v-model:open="seoStructureOpen" :default-open="true">
          <div class="flex">
            <CollapsibleTrigger
              class="w-3 flex-shrink-0 flex-grow-0 hover:bg-muted rounded transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
              :aria-label="`${seoStructureOpen ? 'Collapse' : 'Expand'} SEO Structure section`">
              <LucideChevronDown
                v-if="seoStructureOpen"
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
              href="#document_seo_structure"
              class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer hover:bg-muted rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
              :aria-current="currentSection === 'document_seo_structure' ? 'location' : undefined"
              @click.prevent="handleNavigate('#document_seo_structure')">
              <LucideShapes
                class="mr-2 flex-shrink-0 flex-grow-0 color-icon"
                :stroke-width="1"
                :size="16" />
              SEO Structure
            </NuxtLink>
          </div>
          <CollapsibleContent class="overflow-visible">
            <ul class="pl-10">
              <li>
                <NuxtLink
                  href="#document_seo_structure"
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer hover:bg-muted rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
                  :aria-current="currentSection === 'document_seo_structure' ? 'location' : undefined"
                  @click.prevent="handleNavigate('#document_seo_structure')">
                  <span class="line-clamp-1">Section</span>
                </NuxtLink>
              </li>
              <li>
                <NuxtLink
                  href="#document_seo_structure_meta"
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer hover:bg-muted rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
                  :aria-current="currentSection === 'document_seo_structure_meta' ? 'location' : undefined"
                  @click.prevent="handleNavigate('#document_seo_structure_meta')">
                  <span class="line-clamp-1">Meta</span>
                </NuxtLink>
              </li>
              <li>
                <NuxtLink
                  href="#document_seo_structure_headlines"
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer hover:bg-muted rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
                  :aria-current="currentSection === 'document_seo_structure_headlines' ? 'location' : undefined"
                  @click.prevent="handleNavigate('#document_seo_structure_headlines')">
                  <span class="line-clamp-1">Headlines</span>
                </NuxtLink>
              </li>
              <li v-if="false">
                <NuxtLink
                  href="#document_seo_structure_indexability"
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer hover:bg-muted rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
                  :aria-current="currentSection === 'document_seo_structure_indexability' ? 'location' : undefined"
                  @click.prevent="
                    handleNavigate('#document_seo_structure_indexability')
                  ">
                  <span class="line-clamp-1">Indexability</span>
                </NuxtLink>
              </li>
              <li>
                <NuxtLink
                  href="#document_seo_structure_social"
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer hover:bg-muted rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
                  :aria-current="currentSection === 'document_seo_structure_social' ? 'location' : undefined"
                  @click.prevent="handleNavigate('#document_seo_structure_social')">
                  <span class="line-clamp-1">Social</span>
                </NuxtLink>
              </li>
              <li>
                <NuxtLink
                  href="#document_seo_structure_images"
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer hover:bg-muted rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
                  :aria-current="currentSection === 'document_seo_structure_images' ? 'location' : undefined"
                  @click.prevent="handleNavigate('#document_seo_structure_images')">
                  <span class="line-clamp-1">Images</span>
                </NuxtLink>
              </li>
              <li>
                <NuxtLink
                  href="#document_seo_structure_links"
                  class="flex color-text-muted px-1 py-2 flex-1 cursor-pointer hover:bg-muted rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1"
                  :aria-current="currentSection === 'document_seo_structure_links' ? 'location' : undefined"
                  @click.prevent="handleNavigate('#document_seo_structure_links')">
                  <span class="line-clamp-1">Links</span>
                </NuxtLink>
              </li>
            </ul>
          </CollapsibleContent>
        </Collapsible>
      </li>
    </ul>
  </nav>
</template>

<script lang="ts" setup>
import {
  LucideChevronDown,
  LucideMenuSquare,
  LucidePieChart,
  LucideShapes,
  LucideGitCompare,
  LucideTextSelect,
  LucideChevronRight
} from 'lucide-vue-next'

const emit = defineEmits(['navigate'])

// Separate state for each collapsible section
const performanceOpen = ref(true)
const keywordOpen = ref(true)
const seoStructureOpen = ref(true)

// Track current active section
const currentSection = ref<string>('')

const { scrollToAnchor } = useAnchorScroll({
  toAnchor: {
    scrollOptions: {
      behavior: 'smooth',
      offsetTop: -96
    },
    target: undefined!
  }
})

const handleNavigate = (anchor: string) => {
  // Update current section
  currentSection.value = anchor.replace('#', '')

  // Scroll to section
  scrollToAnchor(anchor)

  // Focus the target section for accessibility
  nextTick(() => {
    const targetElement = document.querySelector(anchor)
    if (targetElement) {
      // Make the section focusable
      targetElement.setAttribute('tabindex', '-1')
      // Focus the section
      ;(targetElement as HTMLElement).focus({ preventScroll: true })

      // Remove tabindex after blur to keep DOM clean
      const handleBlur = () => {
        targetElement.removeAttribute('tabindex')
        targetElement.removeEventListener('blur', handleBlur)
      }
      targetElement.addEventListener('blur', handleBlur)
    }
  })

  // Emit navigate event (for mobile sidebar closing)
  emit('navigate')
}

// Optional: Track scroll position to update currentSection automatically
onMounted(() => {
  const observer = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting && entry.target.id) {
          currentSection.value = entry.target.id
        }
      })
    },
    {
      rootMargin: '-100px 0px -66% 0px',
      threshold: 0
    }
  )

  // Observe all sections
  const sections = document.querySelectorAll('[id^="document_"]')
  sections.forEach((section) => observer.observe(section))

  // Cleanup
  onUnmounted(() => {
    sections.forEach((section) => observer.unobserve(section))
  })
})
</script>

<style></style>

<template>
  <DocumentSection
    title="AI Competitor Analysis"
    id="document_ai_competitor_analysis"
    v-show="previewState || mode === 'edit'">
    <template v-slot:icon>
      <LucideGitCompare
        :stroke-width="1"
        :size="16" />
    </template>
    <template
      v-slot:button
      v-if="data && mode === 'edit'">
      <Sheet v-if="!loading && data.domestic_is_first != true">
        <SheetTrigger as-child>
          <Button>
            Open Competitor Analysis
            <LucideMoveDiagonal
              class="ml-1"
              :size="16"
              :stroke-width="1" />
          </Button>
        </SheetTrigger>
        <SheetContent
          class="h-screen w-screen p-0"
          side="bottom">
          <SheetHeader class="px-3 py-2 shadow-sm border-b h-14">
            <SheetTitle class="text-sm flex gap-2 items-center">
              <div
                class="w-9 h-9 rounded-lg border bg-background flex items-center justify-center shrink-0">
                <LucideTextSelect
                  :size="16"
                  :stroke-width="1" />
              </div>
              Competitive Analysis
            </SheetTitle>
          </SheetHeader>
          <div
            class="color-bg-subtle py-4 px-4 w-full h-[calc(100vh-3.5rem)] overflow-auto visiblescrollbar">
            <div class="text-sm w-full">
              <DocumentCompetitorAnalysisGrid :competitors="competitors" />
            </div>
          </div>
        </SheetContent>
      </Sheet>
    </template>
    <div
      class="color-bg p-4 rounded-lg shadow-sm-strong"
      v-if="!loading && data && data.domestic_is_first != true">
      <DocumentEditSection
        v-if="data.section_text"
        :section-title="'Section'"
        :editText="data.section_text.trim()"
        :preview-state="previewState"
        @update:preview-state="updatePreviewState"
        section="competitor_analysis"
        :mode="mode" />

      <div
        class="color-bg my-8 rounded-xl"
        v-show="previewState">
        <Accordion
          type="single"
          class="w-full"
          v-for="competitor in competitors"
          :key="competitor.number"
          v-model="accordion[competitor.number!]"
          collapsible>
          <AccordionItem :value="competitor.number!.toString()">
            <AccordionTrigger class="">
              #{{ competitor.number }} {{ competitor.name }}
            </AccordionTrigger>
            <AccordionContent>
              <Table>
                <TableBody>
                  <TableRow class="border-0">
                    <TableHead class="w-44">URL</TableHead>
                    <TableCell>{{ competitor.url }}</TableCell>
                  </TableRow>
                  <TableRow class="border-0">
                    <TableHead class="w-44">Page Type</TableHead>
                    <TableCell>
                      <Badge
                        variant="outline"
                        class="font-normal">
                        {{ competitor.page_type }}
                      </Badge>
                    </TableCell>
                  </TableRow>
                  <TableRow class="border-0">
                    <TableHead class="w-44">Title</TableHead>
                    <TableCell>
                      {{ competitor.title || 'No title available' }}
                    </TableCell>
                  </TableRow>
                  <template
                    v-if="!competitor.errors || competitor.errors.length === 0">
                    <TableRow class="border-0">
                      <TableHead class="w-44">Meta Description</TableHead>
                      <TableCell>
                        {{
                          competitor.meta_description ||
                          'No meta description available'
                        }}
                      </TableCell>
                    </TableRow>
                    <TableRow class="border-0">
                      <TableHead class="w-44 align-top">
                        Headings Structure
                      </TableHead>
                      <TableCell>
                        <div class="heading-structure">
                          <div
                            v-if="
                              Array.isArray(competitor.heading_structure) &&
                              competitor.heading_structure.length > 0
                            ">
                            <div
                              v-for="(
                                heading, index
                              ) in competitor.heading_structure"
                              :key="index"
                              class="heading-item"
                              :class="`h${(heading as Heading).level}`">
                              <span class="heading-tag">
                                H{{ (heading as Heading).level }}
                              </span>
                              <span class="heading-text">
                                {{ (heading as Heading).text }}
                              </span>
                            </div>
                          </div>
                          <div v-else>No headings found</div>
                        </div>
                      </TableCell>
                    </TableRow>
                    <!-- <TableRow class="border-0">
                    <TableHead class="w-44">FAQs</TableHead>
                    <TableCell>
                      <VueShowdown :markdown="competitor.faqs" />
                    </TableCell>
                  </TableRow>
                  <TableRow class="border-0">
                    <TableHead class="w-44">CTA Position</TableHead>
                    <TableCell>
                      <VueShowdown :markdown="competitor.cta_position" />
                    </TableCell>
                  </TableRow> -->
                    <TableRow class="border-0">
                      <TableHead class="w-44">Word Count</TableHead>
                      <TableCell>{{ competitor.word_count }}</TableCell>
                    </TableRow>
                    <TableRow class="border-0">
                      <TableHead class="w-44">Images</TableHead>
                      <TableCell>
                        {{ competitor.image_count || 0 }} image{{
                          competitor.image_count !== 1 ? 's' : ''
                        }}
                      </TableCell>
                    </TableRow>

                    <TableRow class="border-0">
                      <TableHead class="w-44">Tables</TableHead>
                      <TableCell>
                        {{ competitor.table_count || 0 }} table{{
                          competitor.table_count !== 1 ? 's' : ''
                        }}
                      </TableCell>
                    </TableRow>
                    <!-- <TableRow class="border-0">
                  <TableHead class="w-44">FAQs</TableHead>
                  <TableCell>
                    {{ competitor.faq_count || 0 }} FAQ{{ competitor.faq_count !== 1 ? 's' : '' }}
                  </TableCell>
                </TableRow> -->
                    <TableRow class="border-0">
                      <TableHead class="w-44">Internal Links</TableHead>
                      <TableCell>
                        {{ competitor.internal_links || 0 }}
                      </TableCell>
                    </TableRow>
                    <TableRow class="border-0">
                      <TableHead class="w-44">External Links</TableHead>
                      <TableCell>
                        {{ competitor.external_links || 0 }}
                      </TableCell>
                    </TableRow>
                    <TableRow class="border-0">
                      <TableHead class="w-44">Key Findings</TableHead>
                      <TableCell>
                        <div
                          class="flex items-center mb-2"
                          v-if="competitor.ai_insights">
                          <Badge
                            variant="secondary"
                            class="mr-2">
                            AI
                          </Badge>
                          <span class="text-sm text-muted-foreground">
                            AI-generated insights
                          </span>
                        </div>
                        <!-- Display AI insights directly from the bridge table -->
                        <div v-if="competitor.ai_insights">
                          <VueShowdown
                            v-if="
                              typeof competitor.ai_insights === 'object' &&
                              competitor.ai_insights !== null &&
                              competitor.ai_insights.summary
                            "
                            :markdown="competitor.ai_insights.summary"
                            class="markdown-content" />
                          <VueShowdown
                            v-else-if="
                              typeof competitor.ai_insights === 'string'
                            "
                            :markdown="competitor.ai_insights"
                            class="markdown-content" />
                        </div>
                        <!-- Fallback to key_findings if no AI insights -->
                        <VueShowdown
                          v-else
                          :markdown="
                            formatMarkdownContent(
                              competitor.key_findings ||
                                'No key findings available'
                            )
                          " />
                      </TableCell>
                    </TableRow>
                  </template>
                </TableBody>
              </Table>
              <div v-if="competitor.errors && competitor.errors.length > 0">
                <div class="my-12 gap-6 flex items-center">
                  <div
                    class="flex mx-auto gap-2 items-center color-bg-info-muted py-6 px-8 text-base">
                    <InfoIcon
                      :strokeWidth="1"
                      :size="24" />
                    <div class="flex-1">
                      <div>
                        Unable to retrieve data due to an issue on the
                        competitor's website.
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </AccordionContent>
          </AccordionItem>
        </Accordion>
      </div>
    </div>
    <div
      class="color-bg p-4 rounded-lg shadow-sm-strong relative text-sm"
      v-if="data && data.domestic_is_first === true">
      <div class="flex gap-2 flex-wrap my-10">
        <Skeleton class="animate-none h-2 w-14" />
        <Skeleton class="animate-none h-2 w-12" />
        <Skeleton class="animate-none h-2 w-32" />
        <Skeleton class="animate-none h-2 w-20" />
        <Skeleton class="animate-none h-2 w-16" />
        <Skeleton class="animate-none h-2 w-48" />
        <Skeleton class="animate-none h-2 w-24" />
        <Skeleton class="animate-none h-2 w-24" />
        <Skeleton class="animate-none h-2 w-24" />
        <Skeleton class="animate-none h-2 w-8" />
        <Skeleton class="animate-none h-2 w-24" />
        <Skeleton class="animate-none h-2 w-16" />
        <Skeleton class="animate-none h-2 w-48" />
        <Skeleton class="animate-none h-2 w-12" />
        <Skeleton class="animate-none h-2 w-24" />
      </div>
      <div
        class="border rounded flex p-4 gap-2 items-center mt-6"
        v-for="i in 3"
        :key="i">
        <Skeleton class="animate-none h-2 w-8" />
        <Skeleton class="animate-none h-6 w-6" />
        <Skeleton class="animate-none h-2 w-24" />
      </div>
      <div
        class="absolute w-full h-full flex items-center justify-center top-0 left-0 pb-12">
        <div class="py-6 px-8 color-bg-info-muted flex gap-2">
          <InfoIcon
            :strokeWidth="1"
            :size="24" />
          This page is already at the top rank -#1. No competitor analysis will
          be generated.
        </div>
      </div>
    </div>
    <DocumentSectionLoader
      v-if="loading"
      title="AI Competitor Analysis is loading... " />
    <Separator
      class="print:hidden mt-12"
      v-if="mode === 'edit' || data?.display" />
  </DocumentSection>
</template>

<script lang="ts" setup>
import {
  LucideGitCompare,
  LucideMoveDiagonal,
  LucideTextSelect,
  LucideChevronDown,
  InfoIcon
} from 'lucide-vue-next'
import { VueShowdown } from 'vue-showdown'
import { Collapsible } from '@/components/ui/collapsible'
import {
  CollapsibleTrigger,
  CollapsibleContent
} from '@/components/ui/collapsible'
import { Badge } from '@/components/ui/badge'

// Define the heading interface
interface Heading {
  level: number
  text: string
  position: number
}

const props = defineProps<{
  data?: DocumenCompetitorAnalysis | null
  documentId: string
  loading: boolean
  mode: string
}>()

let competitors: any[] = []

const mode = computed(() => props.mode)

const previewState = ref(props.data?.display ?? false)

watch(
  props,
  async (newProps) => {
    if (newProps.data && newProps.data.display) {
      previewState.value = newProps.data.display
    }
    if (newProps.data) {
      competitors = newProps.data.competitors
    }
  },
  { once: true }
)

const updatePreviewState = (newState: boolean) => {
  previewState.value = newState
}

const accordion = ref<string[]>([])

watch(
  () => props.mode,
  (newValue) => {
    if (newValue === 'preview') {
      if (Array.isArray(competitors)) {
        competitors.forEach((competitor: any) => {
          accordion.value[competitor.number!] = competitor.number!.toString()
        })
      }
    }
  }
)

const formatKey = (key: string) => {
  return key.replace(/_/g, ' ')
}

// Convert any value to a proper markdown string
const formatMarkdownContent = (content: any): string => {
  if (Array.isArray(content)) {
    return content.join('\n\n') // Join array items with paragraphs
  } else if (typeof content === 'string') {
    return content
  } else if (content && typeof content === 'object') {
    try {
      return JSON.stringify(content)
    } catch (e) {
      return String(content)
    }
  } else {
    return String(content || '')
  }
}
</script>

<style scoped>
.heading-structure {
  overflow-y: auto;
  padding: 0.5rem;
  border-radius: 0.25rem;
}

.heading-item {
  /* margin-bottom: 0.5rem; */
  display: flex;
  align-items: flex-start;
  padding: 0.25rem 0.5rem;
  border-radius: 0.25rem;
  transition: background-color 0.2s;
}

.heading-item:hover {
  background-color: rgba(0, 0, 0, 0.05);
}

.heading-tag {
  display: inline-block;
  min-width: 2.5rem;
  font-weight: bold;
  margin-right: 0.5rem;
  color: #666;
  font-size: 0.85rem;
  background-color: rgba(0, 0, 0, 0.05);
  padding: 0.1rem 0.3rem;
  border-radius: 0.25rem;
  text-align: center;
}

.heading-text {
  flex: 1;
  line-height: 1.4;
}

/* Indentation based on heading level */
.heading-item.h1 {
  margin-left: 0;
  font-weight: bold;
}

.heading-item.h2,
.heading-item.h3,
.heading-item.h4,
.heading-item.h5,
.heading-item.h6 {
  position: relative;
}

.heading-item.h2::before,
.heading-item.h3::before,
.heading-item.h4::before,
.heading-item.h5::before,
.heading-item.h6::before {
  content: '';
  position: absolute;
  left: -1rem;
  top: 0.7rem;
  width: 0.75rem;
  height: 1px;
  background-color: #ddd;
}

.heading-item.h2::after,
.heading-item.h3::after,
.heading-item.h4::after,
.heading-item.h5::after,
.heading-item.h6::after {
  content: '';
  position: absolute;
  left: -1rem;
  top: 0;
  width: 1px;
  height: 0.7rem;
  background-color: #ddd;
}

/* Indentation based on heading level */
.heading-item.h2 {
  margin-left: 1.5rem;
}

.heading-item.h3 {
  margin-left: 3rem;
}

.heading-item.h4 {
  margin-left: 4.5rem;
  font-size: 0.95rem;
}

.heading-item.h5 {
  margin-left: 6rem;
  font-size: 0.9rem;
}

.heading-item.h6 {
  margin-left: 7.5rem;
  font-size: 0.85rem;
  color: #666;
}
</style>

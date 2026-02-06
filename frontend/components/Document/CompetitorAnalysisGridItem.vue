<template>
  <section
    class="w-full border color-border p-4 rounded-md h-44 color-bg"
    v-if="!minimizeState"
    :style="{ gridColumn: columnNumber, gridRow: 1 }"
    :aria-label="`Competitor analysis for ${item.name}`"
    role="region">
    <div class="flex items-start text-xs mb-2">
      <span
        :class="{
          'bg-green-100 text-green-700': item.number === 1,
          'bg-yellow-100 text-yellow-700': item.number === 2,
          'bg-orange-100 text-orange-700': item.number === 3,
          'color-bg-elevated': item.number && item.number > 3
        }"
        class="w-8 h-8 mr-2 text-sm font-bold flex items-center justify-center rounded-full">
        #{{ item.number }}
      </span>
      <div class="flex flex-col flex-1 items-start">
        <TooltipProvider>
          <Tooltip>
            <TooltipTrigger as-child>
              <button class="mr-2 cursor-default inline-block">
                {{ item.name }}
              </button>
            </TooltipTrigger>
            <TooltipContent
              class="py-2 px-3"
              :side="'top'">
              <a
                :href="item.url"
                target="_blank"
                class="underline">
                {{ item.url }}
              </a>
              <TooltipArrow
                class="fill-black"
                :width="8" />
            </TooltipContent>
          </Tooltip>
        </TooltipProvider>
        <div class="flex items-center text-xs">
          <span class="mr-2 color-text-muted">
            Type: {{ item.page_type }}
          </span>
          <span class="color-text-muted">Words: {{ item.word_count }}</span>
        </div>
      </div>

      <Button
        variant="ghost"
        class="ml-auto p-0 w-5 h-5"
        aria-label="Minimize competitor item"
        @click="toggleMinimize(item.number ?? 0)">
        <LucideMinimize2
          :size="16"
          :stroke-width="1" />
      </Button>
    </div>

    <h3 class="font-semibold mb-1">{{ item.title }}</h3>
    <div class="text-xs">{{ item.meta_description }}</div>
  </section>

  <section
    v-else
    class="row-span-8 flex flex-col items-center color-bg p-4 gap-4 border color-border rounded-md"
    :aria-label="`Minimized competitor analysis for ${item.name}`"
    role="region">
    <Button
      variant="ghost"
      class="p-0 w-5 h-5"
      aria-label="Maximize competitor item"
      @click="toggleMinimize(item.number ?? 0)">
      <LucideMaximize2
        :size="12"
        :stroke-width="1" />
    </Button>
    <span
      :class="{
        'bg-green-100 text-green-700': item.number === 1,
        'bg-yellow-100 text-yellow-700': item.number === 2,
        'bg-orange-100 text-orange-700': item.number === 3,
        'color-bg-elevated': item.number && item.number > 3
      }"
      class="w-8 h-8 text-sm font-bold flex items-center justify-center rounded-full">
      #{{ item.number }}
    </span>
    <span class="cursor-pointer text-top-bottom">{{ item.name }}</span>
  </section>

  <section
    class="w-full border color-border rounded-md color-bg-warning-muted"
    v-if="!minimizeState"
    :style="{ gridColumn: columnNumber, gridRow: 2 }"
    :aria-label="`Key findings for ${item.name}`"
    role="region">
    <Accordion
      type="single"
      class="border-0"
      :modelValue="accordionOpenStates.kf ? `keyfindings${item.number}` : ''"
      @update:modelValue="accordionModelUpdated($event, 'kf')"
      collapsible>
      <AccordionItem
        :value="`keyfindings${item.number}`"
        class="border-b-0">
        <AccordionTrigger class="font-semibold border-0">
          <div class="flex items-center gap-2">
            <LucideLightbulb
              :size="16"
              :stroke-width="1.5" />
            <span>Key Findings</span>
          </div>
        </AccordionTrigger>
        <AccordionContent class="border-0">
          <DocumentCompetitorAnalysisGridIItemCollapse
            :modelValue="collapseOpenStates.kf"
            @update:modelValue="collapseModelUpdated($event, 'kf')">
            <div
              v-if="item.ai_insights"
              class="text-xs">
              <div class="flex items-center mb-2">
                <Badge
                  variant="secondary"
                  class="mr-2 text-[10px]">
                  AI
                </Badge>
                <span class="text-xs text-muted-foreground">
                  AI-generated insights
                </span>
              </div>
              <MarkdownViewer
                v-if="typeof item.ai_insights === 'object' && (item.ai_insights as any).summary"
                :markdown="(item.ai_insights as any).summary"
                class="text-xs" />
              <MarkdownViewer
                v-else-if="typeof item.ai_insights === 'string'"
                :markdown="item.ai_insights"
                class="text-xs" />
            </div>
            <MarkdownViewer
              v-else
              :markdown="item.key_findings || 'No key findings available'"
              class="text-xs" />
          </DocumentCompetitorAnalysisGridIItemCollapse>
        </AccordionContent>
      </AccordionItem>
    </Accordion>
  </section>

  <section
    class="w-full border color-border rounded-md color-bg"
    v-if="!minimizeState"
    :style="{ gridColumn: columnNumber, gridRow: 3 }"
    :aria-label="`Headlines for ${item.name}`"
    role="region">
    <Accordion
      class="border-0"
      type="single"
      :modelValue="
        accordionOpenStates.headlines ? `headlines${item.number}` : ''
      "
      @update:modelValue="accordionModelUpdated($event, 'headlines')"
      collapsible>
      <AccordionItem
        :value="`headlines${item.number}`"
        class="border-b-0">
        <AccordionTrigger class="font-semibold border-0">
          <div class="flex items-center gap-2">
            <LucideHeading1
              :size="16"
              :stroke-width="1.5" />
            <span>Headlines</span>
          </div>
        </AccordionTrigger>
        <AccordionContent class="border-t-0">
          <DocumentCompetitorAnalysisGridIItemCollapse
            :modelValue="collapseOpenStates.headlines"
            @update:modelValue="collapseModelUpdated($event, 'headlines')">
            <div v-html="formattedHeadline"></div>
          </DocumentCompetitorAnalysisGridIItemCollapse>
        </AccordionContent>
      </AccordionItem>
    </Accordion>
  </section>

  <!-- <div
    class="w-full border color-border rounded-md color-bg"
    v-if="!minimizeState"
    :style="{ gridColumn: columnNumber, gridRow: 4 }">
    <Accordion
      type="single"
      class="border-0"
      :modelValue="accordionOpenStates.faq ? `faq${item.number}` : ''"
      @update:modelValue="accordionModelUpdated($event, 'faq')"
      collapsible>
      <AccordionItem
        :value="`faq${item.number}`"
        class="border-b-0">
        <AccordionTrigger class="font-semibold border-0">FAQ</AccordionTrigger>
        <AccordionContent class="border-t-0">
          <DocumentCompetitorAnalysisGridIItemCollapse
            :modelValue="collapseOpenStates.faq"
            @update:modelValue="collapseModelUpdated($event, 'faq')">
            <div class="text-xs p-2">
              {{ item.faq_count || 0 }} FAQ{{ item.faq_count !== 1 ? 's' : '' }}
              <div v-if="item.faq_count > 0">
                <MarkdownViewer
                  :markdown="item.faqs"
                  class="text-xs mt-2" />
              </div>
            </div>
          </DocumentCompetitorAnalysisGridIItemCollapse>
        </AccordionContent>
      </AccordionItem>
    </Accordion>
  </div> -->

  <section
    class="w-full border color-border px-4 py-3 rounded-md color-bg"
    v-if="!minimizeState"
    :style="{ gridColumn: columnNumber, gridRow: 5 }"
    :aria-label="`Images data for ${item.name}`"
    role="region">
    <div class="font-semibold flex items-center">
      <div class="flex items-center gap-2">
        <LucideImage
          :size="16"
          :stroke-width="1.5" />
        <span>Images</span>
      </div>
      <span
        class="color-bg-elevated ml-auto py-1 px-2 rounded-md min-w-[48px] text-center">
        {{ item.image_count || 0 }}
      </span>
    </div>
  </section>

  <section
    class="w-full border color-border px-4 py-3 rounded-md color-bg"
    v-if="!minimizeState"
    :style="{ gridColumn: columnNumber, gridRow: 6 }"
    :aria-label="`Tables data for ${item.name}`"
    role="region">
    <div class="font-semibold flex items-center">
      <div class="flex items-center gap-2">
        <LucideTable2
          :size="16"
          :stroke-width="1.5" />
        <span>Tables</span>
      </div>
      <span
        class="color-bg-elevated ml-auto py-1 px-2 rounded-md min-w-[48px] text-center">
        {{ item.table_count || 0 }}
      </span>
    </div>
  </section>

  <section
    class="w-full border color-border px-4 py-3 rounded-md color-bg"
    v-if="!minimizeState"
    :style="{ gridColumn: columnNumber, gridRow: 7 }"
    :aria-label="`Internal links data for ${item.name}`"
    role="region">
    <div class="font-semibold flex items-center">
      <div class="flex items-center gap-2">
        <LucideLink
          :size="16"
          :stroke-width="1.5" />
        <span>Internal links</span>
      </div>
      <span
        class="color-bg-elevated ml-auto py-1 px-2 rounded-md min-w-[48px] text-center">
        {{ item.internal_links }}
      </span>
    </div>
  </section>

  <section
    class="w-full border color-border px-4 py-3 rounded-md color-bg"
    v-if="!minimizeState"
    :style="{ gridColumn: columnNumber, gridRow: 8 }"
    :aria-label="`External links data for ${item.name}`"
    role="region">
    <div class="font-semibold flex items-center">
      <div class="flex items-center gap-2">
        <LucideExternalLink
          :size="16"
          :stroke-width="1.5" />
        <span>External links</span>
      </div>
      <span
        class="color-bg-elevated ml-auto py-1 px-2 rounded-md min-w-[48px] text-center">
        {{ item.external_links }}
      </span>
    </div>
  </section>
</template>

<script lang="ts" setup>
import {
  LucideMaximize2,
  LucideMinimize2,
  LucideImage,
  LucideTable2,
  LucideLink,
  LucideExternalLink,
  LucideHeading1,
  LucideLightbulb
} from 'lucide-vue-next'
import { marked } from 'marked'

const props = defineProps<{
  item: Competitor
  columnNumber: number
  accordionOpenStates: CompetitorAccordionOpenStates
  collapseOpenStates: CompetitorAccordionOpenStates
}>()

const accordionOpenStates = ref(props.accordionOpenStates)
const collapseOpenStates = ref(props.collapseOpenStates)
const minimizeState = ref(false)

const emit = defineEmits([
  'accordionStateChange',
  'collapseStateChange',
  'minimizeGrid'
])

const formattedHeadline = ref('')

watchEffect(async () => {
  if (
    !props.item.heading_structure ||
    !Array.isArray(props.item.heading_structure)
  ) {
    formattedHeadline.value = ''
    return
  }

  try {
    // Process the heading structure array
    let headingsHtml = '<div class="text-xs heading-structure">'

    props.item.heading_structure.forEach((heading) => {
      const level = heading.level || 1
      const text = heading.text || ''
      const margin = (level - 1) * 0.5

      const colorClass =
        level === 1
          ? 'color-text-success'
          : level === 2
          ? 'color-text-warning'
          : level === 3
          ? 'color-text-info'
          : ''

      //Todo: Refactor this to have better HTML structure
      headingsHtml += `<div class="heading-item h${level}" style="margin-left:${margin}em">
        <span class="heading-tag ${colorClass}">H${level}</span>
        <span class="heading-text">${text}</span>
      </div>`
    })

    headingsHtml += '</div>'
    formattedHeadline.value = headingsHtml
  } catch (error) {
    console.error('Error formatting headings:', error)
    formattedHeadline.value =
      '<div class="text-xs">Error displaying headings</div>'
  }
})

const accordionModelUpdated = (
  element: string | string[] | undefined,
  m: keyof CompetitorAccordionOpenStates
) => {
  if (element != undefined) {
    accordionOpenStates.value[m] = true
  } else {
    accordionOpenStates.value[m] = false
  }
  emit('accordionStateChange', accordionOpenStates.value)
}

const collapseModelUpdated = (
  element: boolean,
  m: keyof CompetitorAccordionOpenStates
) => {
  collapseOpenStates.value[m] = element
  emit('collapseStateChange', collapseOpenStates.value)
}

const toggleMinimize = (number: number) => {
  emit('minimizeGrid', number, minimizeState.value)
  minimizeState.value = !minimizeState.value
}
</script>

<style scoped>
.heading-structure {
  max-height: 400px;
  overflow-y: auto;
  padding: 0.5rem;
}

.heading-item {
  display: flex;
  align-items: flex-start;
  margin-bottom: 0.5rem;
  position: relative;
}

.heading-tag {
  display: inline-block;
  min-width: 2rem;
  margin-right: 0.5rem;
  font-weight: bold;
}

.heading-text {
  flex: 1;
  word-break: break-word;
}

/* Indentation and connecting lines for different heading levels */
.heading-item.h2,
.heading-item.h3,
.heading-item.h4,
.heading-item.h5,
.heading-item.h6 {
  position: relative;
  padding-left: 1rem;
}

.heading-item.h2::before,
.heading-item.h3::before,
.heading-item.h4::before,
.heading-item.h5::before,
.heading-item.h6::before {
  content: '';
  position: absolute;
  left: 0;
  top: 0;
  bottom: 0;
  width: 1px;
  background-color: rgba(128, 128, 128, 0.3);
}

.heading-item.h2::after,
.heading-item.h3::after,
.heading-item.h4::after,
.heading-item.h5::after,
.heading-item.h6::after {
  content: '';
  position: absolute;
  left: 0;
  top: 0.6rem;
  width: 0.5rem;
  height: 1px;
  background-color: rgba(128, 128, 128, 0.3);
}

.text-top-bottom {
  writing-mode: vertical-rl;
  text-orientation: mixed;
  transform: rotate(180deg);
}
</style>

<template>
  <DocumentSection
    title="AI Competitor Analysis"
    id="document_ai_competitor_analysis"
    v-show="previewState || mode === 'edit'"
    v-if="!(data && data.keyword_number_1 === true)">
    <template v-slot:icon>
      <LucideGitCompare
        :stroke-width="1"
        :size="16" />
    </template>
    <template
      v-slot:button
      v-if="data && mode === 'edit'">
      <Sheet v-if="!loading">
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
              <Button
                variant="outline"
                class="py-1 px-3">
                <LucideTextSelect
                  :size="16"
                  :stroke-width="1" />
              </Button>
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
      v-if="!loading && data">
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
                      <Badge variant="outline" class="font-normal">
                        {{ competitor.page_type }}
                      </Badge>
                    </TableCell>
                  </TableRow>
                  <TableRow class="border-0">
                    <TableHead class="w-44">Title</TableHead>
                    <TableCell>{{ competitor.title || 'No title available' }}</TableCell>
                  </TableRow>
                  <TableRow class="border-0">
                    <TableHead class="w-44">Meta Description</TableHead>
                    <TableCell>{{ competitor.meta_description || 'No meta description available' }}</TableCell>
                  </TableRow>
                  <TableRow class="border-0">
                    <TableHead class="w-44">Headings Structure</TableHead>
                    <TableCell>
                      <VueShowdown :markdown="competitor.heading_structure" />
                    </TableCell>
                  </TableRow>
                  <TableRow class="border-0">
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
                  </TableRow>
                  <TableRow class="border-0">
                    <TableHead class="w-44">Word Count</TableHead>
                    <TableCell>{{ competitor.word_count }}</TableCell>
                  </TableRow>
                  <TableRow class="border-0">
                    <TableHead class="w-44">Images</TableHead>
                    <TableCell>
                      {{ competitor.images || 'No images found' }}
                    </TableCell>
                  </TableRow>
                </TableBody>
                <TableRow class="border-0">
                  <TableHead class="w-44">Tables</TableHead>
                  <TableCell>
                    <VueShowdown :markdown="competitor.tables || 'No tables found'" />
                  </TableCell>
                </TableRow>
                <TableRow class="border-0">
                  <TableHead class="w-44">Internal Links</TableHead>
                  <TableCell>{{ competitor.internal_links || 0 }}</TableCell>
                </TableRow>
                <TableRow class="border-0">
                  <TableHead class="w-44">External Links</TableHead>
                  <TableCell>{{ competitor.external_links || 0 }}</TableCell>
                </TableRow>
                <TableRow class="border-0">
                  <TableHead class="w-44">Key Findings</TableHead>
                  <TableCell>
                    <VueShowdown :markdown="competitor.key_findings || 'No key findings available'" />
                  </TableCell>
                </TableRow>
              </Table>
            </AccordionContent>
          </AccordionItem>
        </Accordion>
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
  LucideTextSelect
} from 'lucide-vue-next'
import { VueShowdown } from 'vue-showdown'

const props = defineProps<{
  data?: DocumenCompetitorAnalysis | null
  documentId: string
  loading: boolean
  mode: string
}>()

let competitors: Competitor[] = []

const mode = computed(() => props.mode)

const previewState = ref(false)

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
        competitors.forEach((competitor: Competitor) => {
          accordion.value[competitor.number!] = competitor.number!.toString()
        })
      }
    }
  }
)
</script>

<style scoped></style>

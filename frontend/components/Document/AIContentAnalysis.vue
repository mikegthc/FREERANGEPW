<template>
  <DocumentSection
    title="AI Content Analysis"
    id="document_ai_content_analysis"
    v-show="previewState || mode === 'edit'">
    <template v-slot:icon>
      <LucideLayers
        :stroke-width="1"
        :size="16" />
    </template>
    <div
      class="color-bg p-4 rounded-lg shadow-sm-strong"
      v-if="data">
      <div class="border border-dashed rounded-md mb-8">
        <div
          class="flex justify-between items-center border-b border-dashed p-2">
          <div class="uppercase text-xs color-text-disabled">Section</div>
          <DocumentEditSection
            v-if="data && data.section_text"
            :edit-text="data.section_text.trim()"
            section="content_analysis" />
        </div>
        <div class="p-4 text-sm">
          <MarkdownViewer
            :markdown="data.section_text"
            v-if="data" />
        </div>
      </div>

      <div class="color-bg p-4 rounded-lg shadow-sm-strong">
        <Accordion
          type="single"
          class="w-full"
          collapsible
          default-value="ai-content-format-analysis">
          <AccordionItem value="ai-content-format-analysis">
            <AccordionTrigger class="">
              AI Content Format Analysis
            </AccordionTrigger>
            <AccordionContent>
              <VueShowdown :markdown="data.format_analysis" />
            </AccordionContent>
          </AccordionItem>
        </Accordion>
      </div>

      <div class="color-bg p-4 rounded-lg shadow-sm-strong">
        <Accordion
          type="single"
          class="w-full"
          collapsible
          default-value="ai-faq-gap-analysis">
          <AccordionItem value="ai-faq-gap-analysis">
            <AccordionTrigger class="">AI FAQ Gap Analysis</AccordionTrigger>
            <AccordionContent>
              <VueShowdown
                :markdown="data.faq_gap_analysis.text"
                class="mb-6" />
              <Table class="mb-6">
                <TableHeader>
                  <TableRow>
                    <TableHead>Allianz FAQ Coverage by Competitors</TableHead>
                    <TableHead
                      v-for="competitor in data.faq_gap_analysis.faq_coverage
                        .competitors"
                      :key="competitor">
                      {{ competitor }}
                    </TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  <TableRow
                    v-for="coverage in data.faq_gap_analysis.faq_coverage
                      .coverage">
                    <TableCell>{{ coverage.text }}</TableCell>
                    <TableCell
                      v-for="(result, index) in coverage.results"
                      :class="resultTypeClass(result)"
                      class="capitalize">
                      {{ result }}
                    </TableCell>
                  </TableRow>
                </TableBody>
              </Table>

              <div class="mb-6">
                <div class="font-bold mb-4">Suggestions:</div>
                <VueShowdown :markdown="data.faq_gap_analysis.suggestions" />
              </div>

              <div class="mb-6">
                <div class="font-bold mb-4">FAQ Gaps:</div>
                <VueShowdown :markdown="data.faq_gap_analysis.gaps" />
              </div>
            </AccordionContent>
          </AccordionItem>
        </Accordion>
      </div>
    </div>
  </DocumentSection>
</template>

<script lang="ts" setup>
import { VueShowdown } from 'vue-showdown'
import { LucideLayers } from 'lucide-vue-next'

const props = defineProps(['data', 'previewState', 'mode'])

const resultTypeClass = (result: 'detailed' | 'partially' | 'no'): string => {
  const resultClasses = {
    detailed: 'color-text-success',
    partially: 'color-text-warning',
    no: 'color-text-error'
  }
  return resultClasses[result] || ''
}
</script>

<style></style>

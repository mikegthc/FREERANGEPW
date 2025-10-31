<template>
  <div
    class="flex flex-col items-start self-stretch border-b border-b-zinc-200">
    <Accordion
      :type="'multiple'"
      collapsible
      class="w-full border-0">
      <AccordionItem
        :value="`competitor-${competitor.id}`"
        class="border-0 mb-2"
        v-for="competitor in competitorAnalysis?.competitors">
        <AccordionTrigger
          class="p-2 border-0 [&[data-state=open]>div>svg]:rotate-180">
          <div class="flex items-center gap-2 truncate">
            <span
              class="flex w-7 h-7 flex-col justify-center gap-1 rounded-sm uppercase text-center text-xs text-zinc-500 color-bg-elevated">
              # {{ competitor.number }}
            </span>
            <span class="font-semibold truncate">
              {{ competitor.name }}
            </span>
          </div>
          <template v-slot:icon>
            <div
              class="flex gap-1 border rounded-full py-1 px-2 flex-shrink-0 flex-grow-0">
              <span class="text-xs text-zinc-500">
                Headlines: {{ competitor.heading_structure?.length ?? 0 }}
              </span>
              <ChevronDownIcon
                class="h-4 w-4 shrink-0 text-muted-foreground transition-transform duration-200" />
            </div>
          </template>
        </AccordionTrigger>
        <AccordionContent class="border-0 p-0">
          <div class="flex flex-col">
            <div
              class="flex items-start gap-2 flex-1 p-2 border-b border-dashed"
              v-for="heading in competitor.heading_structure">
              <div
                class="flex w-7 h-7 flex-col justify-center gap-1 rounded-sm uppercase text-center text-xs"
                :class="getHeadingColorClasses(`h${heading.level}`)">
                {{ `h${heading.level}` }}
              </div>
              <div class="flex-1 text-sm">
                <span class="">{{ heading.text }}</span>
              </div>
            </div>
          </div>
        </AccordionContent>
      </AccordionItem>
    </Accordion>
  </div>
</template>

<script lang="ts" setup>
import { ChevronDownIcon, LucideCopy } from 'lucide-vue-next'
import { useContentStore } from '~/store/content'

const { competitorAnalysis } = useContentStore()

const copyToClipboard = (text: string) => {
  navigator.clipboard.writeText(text)
}

const getHeadingColorClasses = (type: string) => {
  const headingLevel = type.substring(1, 2)

  switch (headingLevel) {
    case '1':
      return 'text-emerald-700 border-green-200 bg-green-50'
      break
    case '2':
      return 'text-yellow-700 border-yellow-200 bg-yellow-50'
      break
    case '3':
      return 'text-blue-600 border-blue-200 bg-blue-50'
      break
    default:
      return 'color-border color-bg-subtle'
  }
}
</script>

<template>
  <Accordion
    :type="'multiple'"
    collapsible
    class="w-full border-0 border-b rounded-none">
    <AccordionItem
      :value="`competitor-${competitor.id}`"
      class="border-0 mb-2">
      <AccordionTrigger
        class="p-2 border-0 [&[data-state=open]>div>svg]:rotate-180 text-sm hover:no-underline hover:bg-muted transition-colors">
        <div class="flex items-center gap-2 truncate">
          <span
            class="flex w-7 h-7 flex-col justify-center gap-1 rounded-sm uppercase text-center text-xs text-zinc-500 color-bg-elevated">
            # {{ competitor.number }}
          </span>
          <TooltipProvider>
            <Tooltip>
              <TooltipTrigger as-child>
                <span class="font-semibold truncate hover:underline">
                  {{ competitor.name }}
                </span>
              </TooltipTrigger>
              <TooltipContent>
                <p>
                  <a
                    :href="competitor.url"
                    target="_blank"
                    class="hover:underline">
                    {{ competitor.url }}
                  </a>
                </p>
              </TooltipContent>
            </Tooltip>
          </TooltipProvider>
        </div>
      </AccordionTrigger>
      <AccordionContent class="border-0 px-0 py-4">
        <div class="flex flex-col">
          <div class="flex p-2 text-xs color-text-muted gap-2">
            <div class="">Words: {{ competitor.word_count }}</div>
            <span class="text-disabled">|</span>
            <div class="border-l">
              Headlines: {{ competitor.heading_structure?.length ?? 0 }}
            </div>
            <span class="text-disabled">|</span>
            <div class="border-l">
              Links:
              {{ competitor.internal_links + competitor.external_links }}
            </div>
          </div>
          <div class="flex flex-col gap-1 p-2">
            <div
              class="font-semibold text-sm flex gap-2 items-start justify-between group">
              <a
                :href="competitor.url"
                target="_blank"
                class="hover:underline">
                {{ competitor.title }}
              </a>
              <TooltipProvider>
                <Tooltip>
                  <TooltipTrigger as-child>
                    <button
                      class="invisible group-hover:visible shrink-0 cursor-pointer"
                      @click.stop="copyToClipboard(competitor.title)"
                      aria-label="Copy to clipboard">
                      <LucideCopy class="w-4 h-4" />
                    </button>
                  </TooltipTrigger>
                  <TooltipContent>Copy to clipboard</TooltipContent>
                </Tooltip>
              </TooltipProvider>
            </div>
            <div class="text-xs flex gap-2 items-start justify-between group">
              <span>{{ competitor.meta_description }}</span>
              <TooltipProvider>
                <Tooltip>
                  <TooltipTrigger as-child>
                    <button
                      class="invisible group-hover:visible shrink-0 cursor-pointer"
                      @click.stop="copyToClipboard(competitor.meta_description)"
                      aria-label="Copy to clipboard">
                      <LucideCopy class="w-4 h-4" />
                    </button>
                  </TooltipTrigger>
                  <TooltipContent>Copy to clipboard</TooltipContent>
                </Tooltip>
              </TooltipProvider>
            </div>
          </div>
          <div class="flex flex-col">
            <div
              class="flex items-start gap-2 flex-1 p-2 border-t first:border-t-0 border-dashed group"
              v-for="heading in limitHeadings">
              <div
                class="flex w-7 h-7 flex-col justify-center gap-1 rounded-sm uppercase text-center text-xs"
                :class="getHeadingColorClasses(`h${heading.level}`)">
                {{ `h${heading.level}` }}
              </div>
              <div class="flex-1 text-sm">
                <span class="">{{ heading.text }}</span>
              </div>
              <TooltipProvider>
                <Tooltip>
                  <TooltipTrigger as-child>
                    <Button
                      @click="copyToClipboard(heading.text)"
                      class="text-left text-xs color-text-muted px-2 py-1 h-6 flex invisible group-hover:visible cursor-pointer"
                      size="sm"
                      variant="link"
                      aria-label="Copy to clipboard">
                      <LucideCopy
                        class="h-4 w-4 shrink-0 text-muted-foreground transition-transform duration-200" />
                    </Button>
                  </TooltipTrigger>
                  <TooltipContent>Copy to clipboard</TooltipContent>
                </Tooltip>
              </TooltipProvider>
            </div>

            <div>
              <Button
                v-if="
                  competitor.heading_structure?.length &&
                  competitor.heading_structure?.length > 10
                "
                @click="toggleShowMore"
                class="text-left text-xs color-text-muted px-2 py-1 h-6 flex gap-1"
                size="sm"
                variant="outline">
                {{
                  showMore
                    ? 'Show less headlines'
                    : `Show more headlines (${
                        competitor.heading_structure?.length - 10
                      })`
                }}
                <LucideChevronDown
                  class="h-4 w-4 shrink-0 text-muted-foreground transition-transform duration-200"
                  :class="{ 'rotate-180': showMore }" />
              </Button>
            </div>
          </div>
        </div>
      </AccordionContent>
    </AccordionItem>
  </Accordion>
</template>

<script lang="ts" setup>
import { ChevronDownIcon, LucideChevronDown, LucideCopy } from 'lucide-vue-next'

const props = defineProps<{
  competitor: Competitor
}>()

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

const showMore = ref(false)

const limitHeadings = computed(() => {
  return showMore.value
    ? props.competitor.heading_structure
    : props.competitor.heading_structure?.slice(0, 10)
})

const toggleShowMore = () => {
  showMore.value = !showMore.value
}
</script>

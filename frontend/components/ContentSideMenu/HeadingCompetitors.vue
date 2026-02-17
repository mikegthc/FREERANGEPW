<template>
  <div
    class="flex flex-col items-start self-stretch border-b border-b-zinc-200">
    <div class="w-full p-2 border-b">
      <div class="flex gap-2">
        <Select v-model="selectedHeadingLevel">
          <SelectTrigger class="h-7 text-xs w-16 color-text-muted">
            <SelectValue placeholder="ALL" />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              <SelectItem value="ALL">ALL</SelectItem>
              <SelectItem value="H1">H1</SelectItem>
              <SelectItem value="H2">H2</SelectItem>
              <SelectItem value="H3">H3</SelectItem>
              <SelectItem value="H4">H4</SelectItem>
              <SelectItem value="H5">H5</SelectItem>
              <SelectItem value="H6">H6</SelectItem>
            </SelectGroup>
          </SelectContent>
        </Select>
        <div class="relative flex-1">
          <LucideSearch
            class="absolute w-4 h-4 left-2 top-1/2 -translate-y-1/2 text-zinc-400" />
          <Input
            v-model="searchQuery"
            type="text"
            placeholder="Search..."
            aria-label="Search"
            class="h-7 text-xs pl-7 pr-2 py-1" />
        </div>
      </div>
    </div>
    <div
      v-if="isLoading"
      class="flex items-center gap-2 p-2 text-xs text-zinc-500">
      <LucideLoader class="w-4 h-4 animate-spin" />
      Loading competitors...
    </div>

    <div
      v-else-if="isRefreshing"
      class="flex items-center gap-2 p-2 text-xs text-zinc-500">
      <LucideLoader class="w-4 h-4 animate-spin" />
      Refreshing competitors...
    </div>

    <Accordion
      v-else
      :type="'multiple'"
      collapsible
      class="w-full border-0">
      <AccordionItem
        v-for="competitor in competitorAnalysis?.competitors"
        :value="`competitor-${competitor.id}`"
        class="border-0 mb-2">
        <AccordionTrigger
          class="p-2 border-0 [&[data-state=open]>div>svg]:rotate-180 text-sm hover:no-underline hover:bg-muted transition-colors">
          <div class="flex items-center gap-2 truncate">
            <span
              class="flex w-7 h-7 flex-col justify-center gap-1 rounded-sm uppercase text-center text-xs text-zinc-500 color-bg-elevated">
              # {{ competitor.number }}
            </span>
            <div class="font-semibold truncate text-sm flex items-center gap-1">
              <span class="text-muted-foreground font-normal">From:</span>
              <TooltipProvider>
                <Tooltip>
                  <TooltipTrigger as-child>
                    <button class="hover:underline">
                      {{ competitor.name }}
                    </button>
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
          </div>
          <template v-slot:icon>
            <div
              class="flex gap-1 border rounded-full py-1 px-2 shrink-0 grow-0">
              <span class="text-xs text-zinc-500">
                Headlines: {{ filteredHeadings(competitor).length }}
              </span>
              <ChevronDownIcon
                class="h-4 w-4 shrink-0 text-muted-foreground transition-transform duration-200" />
            </div>
          </template>
        </AccordionTrigger>
        <AccordionContent class="border-0 p-0">
          <div class="flex flex-col">
            <div
              v-for="heading in filteredHeadings(competitor)"
              class="flex items-start gap-2 flex-1 p-2 border-b border-dashed group">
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
                      class="text-left text-xs color-text-muted px-2 py-1 h-6 flex invisible group-hover:visible"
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
          </div>
        </AccordionContent>
      </AccordionItem>
    </Accordion>
  </div>
</template>

<script lang="ts" setup>
import { computed, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import {
  ChevronDownIcon,
  LucideCopy,
  LucideLoader,
  LucideSearch
} from 'lucide-vue-next'
import { useContentStore } from '~/store/content'
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue
} from '@/components/ui/select'

const contentStore = useContentStore()
const { competitorAnalysis } = storeToRefs(contentStore)

const hasLoadedOnce = ref(false)
watch(
  competitorAnalysis,
  (v) => {
    if (v) hasLoadedOnce.value = true
  },
  { immediate: true }
)

const isLoading = computed(
  () => !hasLoadedOnce.value && !competitorAnalysis.value
)
const isRefreshing = computed(
  () => hasLoadedOnce.value && !competitorAnalysis.value
)

const searchQuery = ref('')
const selectedHeadingLevel = ref('ALL')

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

const filteredHeadings = (competitor: any) => {
  const query = searchQuery.value.trim().toLowerCase()
  const headings = competitor?.heading_structure ?? []

  let filtered = headings

  // Filter by search query
  if (query) {
    filtered = filtered.filter((h: any) =>
      (h?.text ?? '').toLowerCase().includes(query)
    )
  }

  // Filter by heading level
  if (selectedHeadingLevel.value !== 'ALL') {
    const level = parseInt(selectedHeadingLevel.value.substring(1))
    filtered = filtered.filter((h: any) => h?.level === level)
  }

  return filtered
}
</script>

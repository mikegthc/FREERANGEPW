<template>
  <div
    class="flex flex-col items-start self-stretch border-b border-b-zinc-200"
    v-if="!isAIOutlineEmpty || generateLoader">
    <div class="w-full p-2 border-b">
      <div class="flex gap-2">
        <div class="relative flex-1">
          <LucideSearch
            :stroke-width="1"
            class="absolute w-4 h-4 left-2 top-1/2 -translate-y-1/2 text-zinc-400" />
          <Input
            v-model="searchQuery"
            type="text"
            placeholder="Search..."
            class="h-7 text-xs pl-7 pr-2 py-1"
            aria-label="Search" />
        </div>
        <Sheet>
          <TooltipProvider>
            <Tooltip>
              <TooltipTrigger as-child>
                <SheetTrigger as-child>
                  <Button
                    variant="outline"
                    class="w-7 h-7 p-0 color-text-muted">
                    <LucideGitCompare class="w-4 h-4" />
                  </Button>
                </SheetTrigger>
              </TooltipTrigger>
              <TooltipContent>Compare with current outline</TooltipContent>
            </Tooltip>
          </TooltipProvider>
          <SheetContent
            class="h-screen p-0"
            side="bottom">
            <div class="bg-white w-full h-full flex flex-col">
              <SheetHeader class="px-3 py-3 shadow-sm border-b">
                <SheetTitle class="flex gap-2 items-center">
                  Structure Comparison
                </SheetTitle>
              </SheetHeader>

              <ContentSideMenuHeadingAIOutlineCompare class="flex-1 min-h-0" />
            </div>
          </SheetContent>
        </Sheet>
        <TooltipProvider>
          <Tooltip>
            <TooltipTrigger as-child>
              <Button
                class="w-7 h-7 p-0"
                :variant="'outline'"
                @click="generateHeadlines">
                <LucideRefreshCw
                  class="w-4 h-4 text-purple-500"
                  :class="{ 'animate-spin': generateLoader }" />
              </Button>
            </TooltipTrigger>
            <TooltipContent>Regenerate Outline</TooltipContent>
          </Tooltip>
        </TooltipProvider>
      </div>
    </div>
    <div
      class="flex items-center gap-2 flex-1 p-2 border-b border-dashed group self-stretch"
      v-for="heading in filteredHeadings"
      v-if="!generateLoader">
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
    <div
      v-else
      class="flex items-center gap-2 flex-1 p-2 border-b border-dashed group self-stretch"
      v-for="i in 8">
      <Skeleton class="h-7 w-7 rounded-sm" />
      <Skeleton class="h-4 flex-1" />
    </div>
  </div>
  <div v-else>
    <div class="px-4 pt-8 pb-8 flex flex-col items-center justify-center">
      <div class="bg-purple-50 rounded-full p-4 mb-4">
        <LucideSparkles class="w-8 h-8 text-purple-600" />
      </div>
      <h3 class="text-sm font-semibold text-foreground mb-2">
        Generate AI Outline
      </h3>
      <p class="text-xs text-muted-foreground text-center mb-4 max-w-[280px]">
        Let AI create an optimized content structure based on your keywords and
        competitor analysis
      </p>
      <Button
        @click="generateHeadlines"
        class="bg-purple-600 hover:bg-purple-700 text-white px-4 py-2 rounded-md text-xs font-medium transition-colors flex items-center gap-2 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed h-7">
        <LucideSparkles class="w-4 h-4" />
        Generate Outline
      </Button>
    </div>
  </div>
</template>

<script lang="ts" setup>
import { ref } from 'vue'
import {
  LucideSparkles,
  LucideCopy,
  LucideGitCompare,
  LucideRefreshCw,
  LucideSearch
} from 'lucide-vue-next'
import { useContentStore } from '~/store/content'

const contentStore = useContentStore()

const searchQuery = ref('')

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

const isAIOutlineEmpty = computed(() => {
  return (
    !contentStore.aiOutline?.headings ||
    contentStore.aiOutline?.headings?.length === 0
  )
})

const filteredHeadings = computed(() => {
  const query = searchQuery.value.trim().toLowerCase()
  const headings = contentStore.aiOutline?.headings ?? []

  let filtered = headings

  // Filter by search query
  if (query) {
    filtered = filtered.filter((h: any) =>
      (h?.text ?? '').toLowerCase().includes(query)
    )
  }

  return filtered
})

const generateLoader = ref(false)

const generateHeadlines = async () => {
  generateLoader.value = true
  await contentStore.generateAIOutline()
  generateLoader.value = false
}
</script>

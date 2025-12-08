<template>
  <div>
    <TooltipProvider>
      <Tooltip>
        <TooltipTrigger as-child>
          <Button
            variant="outline"
            class="h-7 gap-1.5 px-2 text-muted-foreground cursor-pointer"
            size="sm">
            <component
              :is="computedIcon"
              class="w-4 h-4"
              :strokeWidth="1.5" />
            {{ computedElementCount ?? '-' }}
            <span className="text-sm"></span>
          </Button>
        </TooltipTrigger>
        <TooltipContent>
          <p>
            This project has {{ computedElementCount }}
            {{ computedElementName }} document
          </p>
        </TooltipContent>
      </Tooltip>
    </TooltipProvider>
  </div>
</template>

<script setup lang="ts">
import {
  LucideFileBox,
  LucideFileChartColumn,
  LucideFilePen,
  LucideGitCompare,
  LucideTextSelect
} from 'lucide-vue-next'

const { elements, type } = defineProps<{
  elements?: DocumentHistogramData[]
  type: 'seo_brief' | 'content_optimization'
}>()

const computedElementCount = computed(() => {
  if (!elements || elements.length === 0) return 0
  const element = elements.find(
    (element) => element.document_type.toLowerCase() === type.toLowerCase()
  )
  return element?.count ?? 0
})

const DOCUMENT_TYPES = {
  content_generation: {
    icon: LucideFileBox,
    name: 'Content Generation',
    iconBgColor: 'bg-green-50',
    iconBorderColor: 'border-green-100',
    iconColor: 'text-green-700'
  },
  content_optimization: {
    icon: LucideFilePen,
    name: 'Content Optimization',
    iconBgColor: 'bg-amber-50',
    iconBorderColor: 'border-amber-100',
    iconColor: 'text-amber-700'
  },
  competitor_analysis: {
    icon: LucideGitCompare,
    name: 'Competitor Analysis',
    iconBgColor: 'bg-indigo-50',
    iconBorderColor: 'border-indigo-100',
    iconColor: 'text-indigo-600'
  },
  keyword_analysis: {
    icon: LucideTextSelect,
    name: 'Keyword Analysis',
    iconBgColor: 'bg-teal-50',
    iconBorderColor: 'border-teal-100',
    iconColor: 'text-teal-600'
  },
  seo_brief: {
    icon: LucideFileChartColumn,
    name: 'SEO Brief',
    iconBgColor: 'bg-blue-50',
    iconBorderColor: 'border-blue-100',
    iconColor: 'text-blue-600'
  }
} as const

const computedIcon = computed(() => {
  return DOCUMENT_TYPES[type as keyof typeof DOCUMENT_TYPES]?.icon
})

const computedElementName = computed(() => {
  return DOCUMENT_TYPES[type as keyof typeof DOCUMENT_TYPES]?.name
})
</script>

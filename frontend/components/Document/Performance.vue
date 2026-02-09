<template>
  <DocumentSection
    title="Performance"
    id="document_performance"
    v-show="previewState || mode === 'edit'">
    <template v-slot:icon>
      <LucidePieChart
        :stroke-width="1"
        :size="16" />
    </template>
    <div
      class="color-bg p-4 rounded-lg shadow-sm-strong"
      v-if="!loading && data">
      <DocumentEditSection
        v-if="data && data.section_text"
        :section-title="'Section'"
        :editText="data.section_text.trim()"
        section="performance"
        :preview-state="previewState"
        @update:preview-state="updatePreviewState"
        :mode="mode" />

      <div
        class="border rounded-lg my-8 relative"
        id="document_performance_monthly"
        v-show="previewState">
        <div
          class="text-sm font-semibold border-b p-4 flex justify-between items-center">
          <span>Monthly SEO Performance Metrics</span>
        </div>
        <div class="p-4">
          <ClientOnly>
            <div class="mx-auto relative">
              <div
                role="img"
                :aria-label="chartAriaLabel"
                :aria-describedby="chartDescriptionId"
                class="chart-container">
                <Line
                  v-if="chartData"
                  :data="chartData"
                  :options="chartOptions"
                  class="w-full h-[280px]" />
                <div
                  class="absolute w-full h-full flex items-center justify-center top-0 left-0 pb-12"
                  v-if="
                    !(props.data?.metrics && props.data.metrics.length > 0)
                  ">
                  <div class="py-6 px-8 color-bg-info-muted flex gap-2">
                    <InfoIcon
                      :strokeWidth="1"
                      :size="24" />
                    No performance data found for
                    {{ documentData?.focus_keyword }} in the past 12 months.
                  </div>
                </div>
              </div>
              <!-- Hidden description for screen readers -->
              <div
                :id="chartDescriptionId"
                class="sr-only"
                v-if="chartData">
                {{ chartDescription }}
              </div>
            </div>
          </ClientOnly>
        </div>
        <div class="p-4">
          <div
            v-if="sortedMetrics.length > 0"
            class="mt-8">
            <h3 class="sr-only">Detailed Performance Data Table</h3>
            <Table
              class="text-xs"
              role="table"
              :aria-label="`Detailed monthly performance data for ${
                documentData?.focus_keyword || 'this keyword'
              }`"
              :aria-describedby="chartDescriptionId">
              <TableHeader>
                <TableRow>
                  <TableHead scope="col">Month/Year</TableHead>
                  <TableHead
                    scope="col"
                    class="text-center font-semibold">
                    Clicks
                  </TableHead>
                  <TableHead
                    scope="col"
                    class="text-center font-semibold">
                    Impressions
                  </TableHead>
                  <TableHead
                    scope="col"
                    class="text-center font-semibold">
                    CTR (%)
                  </TableHead>
                  <TableHead
                    scope="col"
                    class="text-center font-semibold">
                    Avg. Position
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                <TableRow
                  v-for="metric in sortedMetrics"
                  :key="metric.month">
                  <TableCell class="font-medium font-xs">
                    <span>{{ formatMonth(metric.month) }}</span>
                    <span class="color-icon-muted ml-1">
                      {{ formatYear(metric.month) }}
                    </span>
                  </TableCell>
                  <TableCell class="text-center">{{ metric.clicks }}</TableCell>
                  <TableCell class="text-center">
                    {{ metric.impressions }}
                  </TableCell>
                  <TableCell class="text-center">{{ metric.ctr }}</TableCell>
                  <TableCell class="text-center">
                    {{ metric.avg_positions }}
                  </TableCell>
                </TableRow>
              </TableBody>
            </Table>
          </div>
        </div>
      </div>

      <div
        class="border rounded-md mb-8"
        id="document_performance_insights"
        v-if="sortedMetrics.length > 0"
        v-show="previewState && (data?.insights || data?.ai_insights)">
        <div
          class="border-b uppercase text-xs color-text-muted p-2 flex items-center">
          <span class="flex-1">Performance Insights</span>
          <Badge
            v-if="data?.ai_insights"
            variant="secondary"
            class="ml-2">
            AI
          </Badge>
        </div>
        <div class="p-4 text-sm">
          <VueShowdown
            :markdown="getAIInsights(data)"
            class="markdown-content" />
        </div>
      </div>
    </div>
    <DocumentSectionLoader
      v-if="loading"
      title="Performance is loading... " />
    <Separator
      class="print:hidden mt-12"
      v-if="mode === 'edit' || data?.display" />
  </DocumentSection>
</template>

<script lang="ts" setup>
import { Info as InfoIcon, LucidePieChart } from 'lucide-vue-next'
import { VueShowdown } from 'vue-showdown'
import { ref, computed, watch } from 'vue'
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend
} from 'chart.js'
import type { ChartOptions } from 'chart.js'
import { Line } from 'vue-chartjs'
import { Badge } from '@/components/ui/badge'
import {
  Collapsible,
  CollapsibleTrigger,
  CollapsibleContent
} from '@/components/ui/collapsible'
import { LucideChevronDown } from 'lucide-vue-next'
import { Button } from '@/components/ui/button'
import type { DocumentItem } from '~/types/document'

// Register ChartJS components
ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Title,
  Tooltip,
  Legend
)

interface Metric {
  month: string
  clicks: number
  impressions: number
  ctr: string
  avg_positions: string
}

const props = defineProps<{
  data: DocumentPerformance | null
  documentId: string
  loading: boolean
  mode: string
}>()

const mode = computed(() => props.mode)
const colorMode = useColorMode()

const previewState = ref(false)

const documentData = inject<Ref<DocumentItem> | null>('documentData', null)

// Accessibility features for the chart
const chartDescriptionId = computed(
  () => `chart-description-${props.documentId}`
)

const chartAriaLabel = computed(() => {
  if (!props.data?.metrics || props.data.metrics.length === 0) {
    return `Performance chart for ${
      documentData?.value?.focus_keyword || 'this keyword'
    }: No data available`
  }

  const keyword = documentData?.value?.focus_keyword || 'this keyword'
  const dataPoints = props.data.metrics.length
  const latestMetric = sortedMetrics.value[0]

  return `Performance chart for ${keyword} showing ${dataPoints} months of data. Latest: ${latestMetric?.clicks} clicks, ${latestMetric?.impressions} impressions, position ${latestMetric?.avg_positions}`
})

const chartDescription = computed(() => {
  if (!props.data?.metrics || props.data.metrics.length === 0) {
    return 'No performance data available for this keyword.'
  }

  const keyword = documentData?.value?.focus_keyword || 'this keyword'
  const metrics = sortedMetrics.value

  let description = `Monthly SEO performance data for ${keyword}. `

  // Add trend information
  if (metrics.length >= 2) {
    const latest = metrics[0]
    const previous = metrics[1]

    const clicksChange = latest.clicks - previous.clicks
    const impressionsChange = latest.impressions - previous.impressions
    const positionChange =
      parseFloat(latest.avg_positions) - parseFloat(previous.avg_positions)

    description += `Recent trends: `

    if (clicksChange > 0) {
      description += `Clicks increased by ${clicksChange}. `
    } else if (clicksChange < 0) {
      description += `Clicks decreased by ${Math.abs(clicksChange)}. `
    }

    if (impressionsChange > 0) {
      description += `Impressions increased by ${impressionsChange}. `
    } else if (impressionsChange < 0) {
      description += `Impressions decreased by ${Math.abs(impressionsChange)}. `
    }

    if (positionChange < 0) {
      description += `Average position improved by ${Math.abs(
        positionChange
      ).toFixed(1)} positions. `
    } else if (positionChange > 0) {
      description += `Average position declined by ${positionChange.toFixed(
        1
      )} positions. `
    }
  }

  description += `Chart shows clicks (blue line), impressions (purple dashed line), and average position (green dash-dot line) over time. `
  description += `Detailed data is available in the table below.`

  return description
})

// Theme-responsive colors
const chartColors = computed(() => {
  const isDark = colorMode.value === 'dark'

  return {
    clicks: isDark ? '#60a5fa' : '#4285f4', // Blue
    impressions: isDark ? '#a78bfa' : '#5e35b1', // Purple
    position: isDark ? '#34d399' : '#10b981', // Green
    grid: isDark ? '#374151' : '#E4E4E4', // Grid lines
    text: isDark ? '#f3f4f6' : '#020817' // Text color
  }
})

watch(
  props,
  async (newProps, oldProps) => {
    if (newProps.data && newProps.data.display) {
      previewState.value = newProps.data.display
    }
  },
  { once: true }
)

const updatePreviewState = (newState: boolean) => {
  previewState.value = newState
}

// Format month and year separately
const formatMonth = (monthYear: string) => {
  return monthYear.split(' ')[0]
}

const formatYear = (monthYear: string) => {
  return monthYear.split(' ')[1]
}

// Helper function to convert month name to number
const getMonthNumber = (monthName: string) => {
  const months = [
    'January',
    'February',
    'March',
    'April',
    'May',
    'June',
    'July',
    'August',
    'September',
    'October',
    'November',
    'December'
  ]
  return months.indexOf(monthName)
}

// Sort metrics from newest to oldest
const sortedMetrics = computed(() => {
  if (!props.data?.metrics) return []
  return [...props.data.metrics].sort((a, b) => {
    const [monthA, yearA] = a.month.split(' ')
    const [monthB, yearB] = b.month.split(' ')

    // Compare years first
    if (yearA !== yearB) {
      return parseInt(yearB || '') - parseInt(yearA || '')
    }

    // If years are equal, compare months
    return getMonthNumber(monthB || '') - getMonthNumber(monthA || '')
  })
})

// Compute chart data
const chartData = computed(() => {
  if (!props.data?.metrics) return null

  // Sort metrics chronologically for the chart (oldest to newest)
  const sortedChartMetrics = [...props.data.metrics].sort((a, b) => {
    const [monthA, yearA] = a.month.split(' ')
    const [monthB, yearB] = b.month.split(' ')

    // Compare years first
    if (yearA !== yearB) {
      return parseInt(yearA || '') - parseInt(yearB || '')
    }

    // If years are equal, compare months
    return getMonthNumber(monthA || '') - getMonthNumber(monthB || '')
  })

  const months = sortedChartMetrics.map((m) => {
    const [month, year] = m.month.split(' ')
    return `${month}\n${year}`
  })

  return {
    labels: months,
    datasets: [
      {
        label: 'Clicks',
        data: sortedChartMetrics.map(
          (m: DocumentPerformanceMetrics) => m.clicks
        ),
        borderColor: chartColors.value.clicks,
        backgroundColor: chartColors.value.clicks,
        borderWidth: 2,
        borderDash: [], // Solid line
        yAxisID: 'clicks',
        tension: 0.4
      },
      {
        label: 'Impressions',
        data: sortedChartMetrics.map(
          (m: DocumentPerformanceMetrics) => m.impressions
        ),
        borderColor: chartColors.value.impressions,
        backgroundColor: chartColors.value.impressions,
        borderWidth: 2,
        borderDash: [4, 4], // Dashed line
        yAxisID: 'clicks',
        tension: 0.4
      },
      {
        label: 'Position',
        data: sortedChartMetrics.map((m: DocumentPerformanceMetrics) =>
          parseFloat(m.avg_positions)
        ),
        borderColor: chartColors.value.position,
        backgroundColor: chartColors.value.position,
        borderWidth: 2,
        borderDash: [10, 10], // Dash-dot pattern
        yAxisID: 'position',
        tension: 0.4
      }
    ]
  }
})

// Chart options
const chartOptions = computed(
  (): ChartOptions<'line'> => ({
    responsive: true,
    maintainAspectRatio: false,
    interaction: {
      mode: 'index' as const,
      intersect: false
    },
    plugins: {
      legend: {
        position: 'bottom' as const,
        labels: {
          usePointStyle: true,
          padding: 20,
          color: chartColors.value.text
        }
      },
      tooltip: {
        mode: 'index' as const,
        intersect: false,
        callbacks: {
          title: function (context: any) {
            return `Month: ${context[0].label}`
          },
          label: function (context: any) {
            const label = context.dataset.label || ''
            const value = context.parsed.y
            if (label === 'Position') {
              return `${label}: ${value.toFixed(1)}`
            }
            return `${label}: ${value.toLocaleString()}`
          }
        }
      }
    },
    scales: {
      x: {
        grid: {
          color: chartColors.value.grid
        },
        ticks: {
          color: chartColors.value.text
        }
      },
      clicks: {
        type: 'linear' as const,
        display: true,
        position: 'left' as const,
        title: {
          display: true,
          text: 'Clicks / Impressions',
          color: chartColors.value.text
        },
        grid: {
          color: chartColors.value.grid
        },
        ticks: {
          color: chartColors.value.text
        }
      },
      position: {
        type: 'linear' as const,
        display: true,
        position: 'right' as const,
        title: {
          display: true,
          text: 'Position',
          color: chartColors.value.text
        },
        grid: {
          display: false
        },
        ticks: {
          color: chartColors.value.text
        },
        reverse: true
      }
    }
  })
)

// Watch for data changes
watch(
  () => props.data,
  () => {
    // No need to render chart here, it's handled by computed property
  },
  { deep: true }
)

// Format key for display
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

// For debugging purposes
const debugMode = ref(process.env.NODE_ENV === 'development')

const logPerformanceData = () => {
  console.log('Performance Data:', props.data)
  if (props.data?.ai_insights) {
    console.log('AI Insights:', props.data.ai_insights)
  }
}

const getAIInsights = (data: DocumentPerformance | null): string => {
  if (!data) return 'No insights available'

  if (data.ai_insights) {
    // Handle both string and object formats
    if (typeof data.ai_insights === 'string') {
      return data.ai_insights
    } else if (
      typeof data.ai_insights === 'object' &&
      data.ai_insights !== null
    ) {
      const aiInsights = data.ai_insights as any
      if (aiInsights.summary) {
        // Use the summary field which should be in the correct language
        return aiInsights.summary
      }
      // Try to stringify the object if it's not in the expected format
      try {
        return JSON.stringify(data.ai_insights)
      } catch (e) {
        return String(data.ai_insights)
      }
    } else {
      return String(data.ai_insights)
    }
  } else if (data.insights) {
    return data.insights
  } else {
    return 'No insights available'
  }
}
</script>

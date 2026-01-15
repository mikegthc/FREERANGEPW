<template>
  <div>
    <!-- Compact Status Badge -->
    <div
      v-if="compact"
      class="w-full">
      <div
        class="flex items-center gap-2 mb-2"
        @click="openDetails">
        <div
          :class="[
            'w-2 h-2 rounded-full',
            status === 'processing' ||
            status === 'running' ||
            status === 'initializing' ||
            status === 'initialized'
              ? 'bg-blue-500 animate-pulse'
              : status === 'completed'
              ? 'bg-green-500'
              : status === 'completed_with_warnings'
              ? 'bg-yellow-500'
              : status === 'failed'
              ? 'bg-red-500'
              : 'bg-gray-300'
          ]"></div>
        <span
          v-if="showLabel"
          class="text-xs text-muted-foreground">
          {{ statusLabel }}
        </span>
        <span
          v-if="status === 'processing' || status === 'running'"
          class="text-xs text-muted-foreground">
          {{ getHumanReadableProgress() }}
        </span>
      </div>

      <!-- Compact Progress Bar -->
      <div
        v-if="status === 'processing' || status === 'running'"
        class="w-full">
        <Progress
          :value="progress"
          :class="progress === 0 ? 'opacity-0' : ''"
          class="h-1" />
      </div>

      <!-- Current Task in Compact Mode -->
      <div
        v-if="status === 'processing' || (status === 'running' && currentTask)"
        class="mt-1 hidden">
        <span class="text-xs text-muted-foreground">{{ currentTask }}</span>
      </div>
    </div>

    <!-- Full Status Card -->
    <div
      v-else
      class="rounded-md border p-4 bg-muted/10">
      <!-- Progress Header -->
      <div class="flex items-center justify-between mb-4">
        <div class="flex items-center gap-2">
          <div
            v-if="
              status === 'processing' ||
              status === 'running' ||
              status === 'initializing' ||
              status === 'initialized'
            "
            class="flex gap-2 items-center">
            <LucideLoader2 class="h-4 w-4 text-blue-500 animate-spin" />
            <span class="font-medium">Processing...</span>
          </div>
          <div
            v-else-if="status === 'completed'"
            class="flex gap-2 items-center">
            <LucideCheckCircle2 class="h-4 w-4 text-green-500" />
            <span class="font-medium">Completed</span>
          </div>
          <div
            v-else-if="status === 'completed_with_warnings'"
            class="flex gap-2 items-center">
            <LucideAlertTriangle class="h-4 w-4 text-yellow-500" />
            <span class="font-medium">Completed with Warnings</span>
          </div>
          <div
            v-else-if="status === 'failed'"
            class="flex gap-2 items-center">
            <LucideXCircle class="h-4 w-4 text-red-500" />
            <span class="font-medium">Failed</span>
          </div>
          <div
            v-else
            class="flex gap-2 items-center">
            <LucideCircle class="h-4 w-4 text-gray-400" />
            <span class="font-medium">Not Started</span>
          </div>
        </div>
        <Badge v-if="status === 'processing' || status === 'running'">
          {{ Math.round(progress) }}%
        </Badge>
      </div>

      <!-- Progress Bar -->
      <div
        v-if="status === 'processing' || status === 'running'"
        class="mb-4">
        <Progress
          :value="progress"
          class="h-2" />
      </div>

      <!-- Current Step -->
      <div
        v-if="status === 'processing' || status === 'running'"
        class="mb-4">
        <div class="flex items-center gap-2 mb-1">
          <span class="text-sm font-medium">Current Task:</span>
          <span class="text-sm">{{ getCurrentStepName() }}</span>
        </div>
        <p class="text-sm text-muted-foreground">
          {{ getCurrentStepDescription() }}
        </p>
      </div>

      <!-- Task Steps Timeline -->
      <div
        v-if="showSteps"
        class="space-y-3 mb-4">
        <div
          v-for="(step, index) in processingSteps"
          :key="index"
          class="flex items-center gap-3 p-2 rounded-md"
          :class="getStepClass(step)">
          <div class="flex-shrink-0">
            <div
              v-if="isStepCompleted(step)"
              class="h-6 w-6 rounded-full bg-green-100 flex items-center justify-center">
              <LucideCheckCircle2 class="h-4 w-4 text-green-600" />
            </div>
            <div
              v-else-if="isStepActive(step)"
              class="h-6 w-6 rounded-full bg-blue-100 flex items-center justify-center">
              <LucideLoader2 class="h-4 w-4 text-blue-600 animate-spin" />
            </div>
            <div
              v-else
              class="h-6 w-6 rounded-full bg-muted flex items-center justify-center">
              <span class="text-xs font-medium">{{ index + 1 }}</span>
            </div>
          </div>
          <div class="flex-1">
            <p class="text-xs font-medium">{{ step.name }}</p>
          </div>
        </div>
      </div>

      <!-- Error Message -->
      <div
        v-if="error"
        class="mt-4">
        <Alert variant="destructive">
          <AlertTitle>Processing Error</AlertTitle>
          <AlertDescription>{{ error }}</AlertDescription>
        </Alert>
      </div>

      <!-- Actions -->
      <div
        v-if="showActions"
        class="mt-4 flex justify-end gap-2">
        <Button
          v-if="status === 'failed'"
          @click="$emit('retry')"
          size="sm">
          <LucideRotateCw class="h-4 w-4 mr-2" />
          Retry
        </Button>
        <Button
          v-if="status === 'processing' || status === 'running'"
          @click="$emit('view-details')"
          size="sm"
          variant="outline">
          View Details
        </Button>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Progress } from '@/components/ui/progress'
import { Button } from '@/components/ui/button'
import { Badge } from '@/components/ui/badge'
import { Alert, AlertTitle, AlertDescription } from '@/components/ui/alert'
import {
  LucideLoader2,
  LucideCheckCircle2,
  LucideXCircle,
  LucideCircle,
  LucideRotateCw,
  LucideAlertTriangle
} from 'lucide-vue-next'

const props = defineProps({
  status: {
    type: String,
    default: 'not_started',
    validator: (value: string) =>
      [
        'not_started',
        'running',
        'processing',
        'completed',
        'completed_with_warnings',
        'failed'
      ].includes(value)
  },
  progress: {
    type: Number,
    default: 0
  },
  currentTask: {
    type: String,
    default: ''
  },
  taskInfo: {
    type: Object,
    default: () => ({})
  },
  error: {
    type: String,
    default: ''
  },
  compact: {
    type: Boolean,
    default: false
  },
  showLabel: {
    type: Boolean,
    default: true
  },
  showSteps: {
    type: Boolean,
    default: true
  },
  showActions: {
    type: Boolean,
    default: true
  }
})

// Debug props
watch(
  () => props.progress,
  (newVal) => {
    console.log('[ProcessingStatus] Progress updated:', newVal)
  },
  { immediate: true }
)

const emit = defineEmits(['retry', 'view-details'])

// Processing steps structure
const processingSteps = [
  {
    name: 'Initialization',
    description: 'Starting document processing',
    taskIdentifier: 'initializing',
    progressRange: [0, 5]
  },
  {
    name: 'Target Pages',
    description: 'Processing tracked pages and content',
    taskIdentifier: 'tracked_pages',
    progressRange: [5, 20]
  },
  {
    name: 'SERP Analysis',
    description: 'Searching for competitors in search results',
    taskIdentifier: 'serp_search',
    progressRange: [20, 40]
  },
  {
    name: 'Competitor Scraping',
    description: 'Scraping competitor content',
    taskIdentifier: 'competitor_scraping',
    progressRange: [40, 60]
  },
  {
    name: 'Content Analysis',
    description: 'Analyzing content and extracting insights',
    taskIdentifier: 'content_analysis',
    progressRange: [60, 80]
  },
  {
    name: 'Keyword Extraction',
    description: 'Extracting and analyzing keywords',
    taskIdentifier: 'keyword_extraction',
    progressRange: [80, 100]
  }
]

// Compute status label
const statusLabel = computed(() => {
  switch (props.status) {
    case 'processing':
    case 'initializing':
    case 'initialized':
    case 'running':
      return 'Processing'
    case 'completed':
      return 'Completed'
    case 'completed_with_warnings':
      return 'Completed with Warnings'
    case 'failed':
      return 'Failed'
    default:
      return 'Not Started'
  }
})

// Get current step name
const getCurrentStepName = () => {
  if (!props.currentTask) return 'Initializing'

  const matchingStep = processingSteps.find((step) =>
    props.currentTask.includes(step.taskIdentifier)
  )

  return matchingStep?.name || 'Processing'
}

// Get current step description
const getCurrentStepDescription = () => {
  if (props.taskInfo?.description) return props.taskInfo.description

  if (!props.currentTask) return 'Preparing document for processing'

  const matchingStep = processingSteps.find((step) =>
    props.currentTask.includes(step.taskIdentifier)
  )

  return matchingStep?.description || 'Processing document content'
}

// Is step active
const isStepActive = (step: any) => {
  if (props.status !== 'processing') return false

  const taskProgress = props.progress
  return (
    (taskProgress >= step.progressRange[0] &&
      taskProgress < step.progressRange[1]) ||
    (props.currentTask && props.currentTask.includes(step.taskIdentifier))
  )
}

// Is step completed
const isStepCompleted = (step: any) => {
  if (props.status === 'completed') return true
  if (props.status !== 'processing') return false

  const taskProgress = props.progress
  return taskProgress >= step.progressRange[1]
}

// Get step class
const getStepClass = (step: any) => {
  if (isStepActive(step)) return 'bg-blue-50 dark:bg-blue-900/10'
  if (isStepCompleted(step)) return 'bg-green-50 dark:bg-green-900/10'
  return ''
}

// Get human readable progress
const getHumanReadableProgress = () => {
  if (props.taskInfo?.description) return props.taskInfo.description
  if (props.progress === 0) return ''
  return `${Math.round(props.progress)}%`
}

// Open details
const openDetails = () => {
  emit('view-details')
}
</script>

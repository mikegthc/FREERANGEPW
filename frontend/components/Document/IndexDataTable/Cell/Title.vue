<template>
  <div class="flex gap-1">
    <div
      class="flex gap-3 pl-4 items-center"
      v-if="computedStatus === 'processing'">
      <Loader2Icon
        class="h-5 w-5 color-icon-muted flex-shrink-0 animate-spin"
        :stroke-width="1"
        :size="20" />
      <div class="font-medium max-w-[500px] truncate">
        {{ doc.title }}
        <br v-if="taskProgressText" />
        <span v-if="taskProgressText" class="font-normal text-xs text-gray-500">
          {{ taskProgressText }}
        </span>
      </div>
    </div>
    <div
      class="flex gap-3 pl-4"
      v-else>
      <component
        :is="getDocumentIcon()"
        class="h-5 w-5 color-icon-muted flex-shrink-0"
        :strokeWidth="1"
        :size="20" />
      <a
        class="hover:underline font-medium max-w-[300px] truncate block"
        :href="`/documents/${doc.id.toString()}`"
        :title="doc.title">
        {{ doc.title }}
      </a>
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  Loader2Icon,
  LucideFileText,
  LucideNewspaper,
  LucideShoppingBag
} from 'lucide-vue-next'

interface StatusColorMap {
  completed: string
  completed_with_warnings: string
  processing: string
  failed: string
  not_started: string
  [key: string]: string
}

const { doc, currentTask, completedTasks, totalTasks } = defineProps<{
  doc: any
  currentTask?: string
  completedTasks?: number
  totalTasks?: number
}>()

const now = ref(new Date())
const createdDate = new Date(doc.created_at)
const minutesToComplete = 5

let intervalId: any = null

// Compute difference in minutes
const diffInMinutes = computed(() => {
  return (now.value.getTime() - createdDate.getTime()) / (1000 * 60)
})

// Compute status - modified to directly use doc.status without time override
const computedStatus = computed(() => {
  // Only use the time-based default if there's no status or for newly created documents
  if (!doc.status || doc.status === 'not_started') {
    if (diffInMinutes.value < minutesToComplete) {
      return 'processing'
    }
  }
  return doc.status
})

// Function to start interval
const startInterval = () => {
  intervalId = setInterval(() => {
    now.value = new Date()
    if (diffInMinutes.value > minutesToComplete) {
      clearInterval(intervalId) // Stop updating once >5 minutes
    }
  }, 5000)
}

onMounted(startInterval)

onUnmounted(() => {
  if (intervalId) {
    clearInterval(intervalId)
  }
})

const getDocumentIcon = () => {
  const iconMap = {
    advisory: LucideFileText,
    blog: LucideNewspaper,
    product: LucideShoppingBag
  }
  return iconMap[doc.page_type as keyof typeof iconMap] || LucideFileText
}

// Add a computed property to format the task text
const taskProgressText = computed(() => {
  if (computedStatus.value !== 'processing') return ''
  
  // Default text if we have no task information
  if (!completedTasks && !totalTasks) {
    return 'Processing document...'
  }

  // Use fixed total of 7 core tasks
  const fixedTotal = 7
  const displayedCompleted = completedTasks || 0
  
  // Format the task count
  const tasks = `[${displayedCompleted}/${fixedTotal}]`
  
  // If we have a current task, show it with the task count
  if (currentTask) {
    return `${tasks} ${currentTask} in progress...`
  }
  
  // Only show "finalizing" when we're at 100% progress or at least 6/7 tasks complete
  if (displayedCompleted >= 6) {
    return `${tasks} Finalizing document...`
  }
  
  // Fallback for when we have task counts but no current task name
  return `${tasks} Processing document...`
})
</script>

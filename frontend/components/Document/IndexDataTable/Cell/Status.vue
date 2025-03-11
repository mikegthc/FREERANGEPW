<template>
  <div class="flex gap-1 justify-center">
    <TooltipProvider>
      <Tooltip>
        <TooltipTrigger as-child>
          <button class="uppercase px-1 rounded-full w-4 h-4 text-center">
            <div
              class="w-3 h-3 rounded-full"
              :class="getStatusClass()"></div>
          </button>
        </TooltipTrigger>
        <TooltipContent
          class="py-2 px-3"
          :side="'bottom'">
          <p>
            <strong>{{ tooltipTitle() }}</strong>
            <br />
            {{ tooltipText() }}
            <span v-if="props.currentTask && props.totalTasks">
              [{{ props.completedTasks }}/{{ props.totalTasks }}] {{ formatTaskName(props.currentTask) }}
              <span v-if="props.processingProgress > 0">
                ({{ Math.round(props.processingProgress) }}% complete)
              </span>
            </span>
          </p>
          <TooltipArrow
            class="fill-black"
            :width="8" />
        </TooltipContent>
      </Tooltip>
    </TooltipProvider>
  </div>
</template>

<script setup lang="ts">
interface StatusColorMap {
  completed: string
  completed_with_warnings: string
  processing: string
  failed: string
  not_started: string
  [key: string]: string
}

const props = defineProps({
  status: {
    type: String,
    required: true
  },
  created_at: {
    type: String,
    required: true
  },
  processingProgress: {
    type: Number,
    default: 0
  },
  currentTask: {
    type: String,
    default: ''
  },
  completedTasks: {
    type: Number,
    default: 0
  },
  totalTasks: {
    type: Number,
    default: 0
  }
})

const formatTaskName = (task: string) => {
  if (!task) return '';
  // Convert snake_case to Title Case and add "in progress..."
  return task.split('_')
    .map(word => word.charAt(0).toUpperCase() + word.slice(1).toLowerCase())
    .join(' ') + ' in progress...'
}

const getStatusClass = () => {
  const statusMap: StatusColorMap = {
    completed: 'bg-green-500',
    completed_with_warnings: 'bg-yellow-500',
    processing: 'bg-blue-500 animate-pulse',
    failed: 'bg-red-500',
    not_started: 'bg-gray-400'
  }

  return statusMap[props.status.toLowerCase()] || 'bg-gray-400'
}

const tooltipTitle = () => {
  const statusMap: Record<string, string> = {
    completed: 'Completed',
    completed_with_warnings: 'Completed with Warnings',
    processing: 'Processing',
    failed: 'Failed',
    not_started: 'Not Started'
  }
  return statusMap[props.status.toLowerCase()] || 'Unknown'
}

const tooltipText = () => {
  const statusMap: Record<string, string> = {
    completed: 'Document processing completed successfully.',
    completed_with_warnings: 'Document processing completed with some warnings.',
    processing: '',  // Empty since we'll show task progress instead
    failed: 'Some sections of the document failed to load. You can still access it, but please try again later if needed.',
    not_started: 'Document processing has not started yet.'
  }
  return statusMap[props.status.toLowerCase()] || ''
}
</script>

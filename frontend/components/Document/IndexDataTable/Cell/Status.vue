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

const { status, created_at } = defineProps(['status', 'created_at'])

const now = ref(new Date())
const createdDate = new Date(created_at)
const minutesToComplete = 5

let intervalId: any = null

// Compute difference in minutes
const diffInMinutes = computed(() => {
  return (now.value.getTime() - createdDate.getTime()) / (1000 * 60)
})

// Compute difference in minutes
const computedStatus = computed(() => {
  if (diffInMinutes.value < minutesToComplete) {
    return 'processing'
  }
  return status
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

const getStatusClass = () => {
  const statusMap: StatusColorMap = {
    completed: 'bg-green-500',
    completed_with_warnings: 'bg-yellow-500',
    processing: 'bg-blue-500 animate-pulse',
    failed: 'bg-red-500',
    not_started: 'bg-gray-400'
  }

  return statusMap[computedStatus.value.toLowerCase()] || 'bg-gray-400'
}

const tooltipTitle = () => {
  const statusMap: Record<string, string> = {
    completed: 'Completed',
    processing: 'Processing',
    failed: 'Failed',
    not_started: 'Not Started'
  }
  return statusMap[computedStatus.value.toLowerCase()] || status
}

const tooltipText = () => {
  const statusMap: Record<string, string> = {
    completed: '',
    processing: 'Please wait. This may take up to 5 minutes.',
    failed:
      'Some sections of the document failed to load. You can still access it, but please try again later if needed.',
    not_started: ''
  }
  return statusMap[computedStatus.value.toLowerCase()]
}
</script>

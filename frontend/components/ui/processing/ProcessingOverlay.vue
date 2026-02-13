<template>
  <Transition name="fade">
    <div
      v-if="isVisible"
      class="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm">
      <div class="w-full max-w-md p-6 bg-background rounded-xl shadow-lg">
        <div class="flex flex-col items-center space-y-6">
          <!-- Header section with title and close button -->
          <div class="flex w-full items-center justify-between">
            <h3 class="text-lg font-medium">
              {{ job?.brief_metadata?.title || 'Processing Brief' }}
            </h3>
            <Button
              v-if="canClose"
              variant="ghost"
              size="icon"
              @click="onClose">
              <XIcon class="h-4 w-4" />
            </Button>
          </div>

          <!-- Progress bar and percentage -->
          <div class="w-full space-y-2">
            <div class="flex justify-between text-sm text-muted-foreground">
              <span
                v-if="
                  job?.step !== 'completed' &&
                  job?.step !== 'completed_with_warnings' &&
                  !isError
                ">
                Processing...
              </span>
              <span v-else-if="isError">Failed</span>
              <span v-else-if="job?.step === 'completed_with_warnings'">
                Completed with Warnings
              </span>
              <span v-else>Completed</span>
              <span>{{ progress }}%</span>
            </div>
            <Progress
              :value="progress"
              :class="progressBarClass" />
          </div>

          <!-- Step timeline visualization -->
          <div class="w-full space-y-4">
            <div
              v-for="(step, index) in formattedHistory"
              :key="index"
              class="grid grid-cols-[25px_1fr] items-start pb-2 last:pb-0 gap-2">
              <div
                class="flex h-8 w-8 shrink-0 items-center justify-center rounded-full border"
                :class="getStepIconClasses(step)">
                <LucideCheck
                  v-if="step.completed"
                  class="h-3.5 w-3.5"
                  :class="{ 'text-primary-foreground': step.completed }" />
                <LucideLoader2
                  v-else-if="step.active"
                  class="h-3.5 w-3.5 animate-spin" />
                <span
                  v-else
                  class="h-1.5 w-1.5 rounded-full bg-border"></span>
              </div>
              <div class="space-y-1">
                <p
                  class="text-sm font-medium leading-none"
                  :class="{
                    'text-muted-foreground': !step.active && !step.completed
                  }">
                  {{ formatStepName(step.step) }}
                </p>
                <p class="text-xs text-muted-foreground">{{ step.message }}</p>
                <p
                  v-if="step.timestamp"
                  class="text-xs text-muted-foreground">
                  {{ formatTimestamp(step.timestamp) }}
                </p>
              </div>
            </div>
          </div>

          <!-- Error message if any -->
          <div
            v-if="isError && firstError"
            class="w-full p-3 bg-destructive/10 text-destructive rounded-md text-sm">
            <p class="font-medium">Processing failed</p>
            <p>{{ firstError }}</p>
          </div>

          <!-- Completion message -->
          <div
            v-if="job?.step === 'completed'"
            class="w-full p-3 bg-primary/10 text-primary rounded-md text-sm">
            <p class="font-medium">Processing completed successfully!</p>
            <p v-if="job?.details?.completed_at">
              Completed at {{ formatTimestamp(job.details.completed_at) }}
            </p>
          </div>

          <!-- Action buttons -->
          <div
            v-if="isError || job?.step === 'completed'"
            class="w-full flex justify-end space-x-2">
            <Button
              v-if="isError"
              variant="outline"
              @click="onRetry">
              <LucideRotateCw class="mr-2 h-4 w-4" />
              Retry
            </Button>
            <Button
              v-if="canClose"
              @click="onClose">
              Close
            </Button>
          </div>
        </div>
      </div>
    </div>
  </Transition>
</template>

<script setup lang="ts">
import { Button } from '../button'
import { Progress } from '../progress'
import { XIcon } from 'lucide-vue-next'
import { LucideCheck, LucideLoader2, LucideRotateCw } from 'lucide-vue-next'
import { ref, computed, watch } from 'vue'

interface HistoryStep {
  step: string
  status: string
  message: string
  timestamp: string
}

interface JobDetails {
  progress: number
  brief_id: number
  errors: Array<any>
  completed_at?: string
}

interface JobData {
  job_id: string
  step: string
  status: string
  message: string
  details: JobDetails
  history: HistoryStep[]
  updated_at: string
  brief_metadata: {
    title?: string
    task_chain?: {
      progress: number
      current_task: string | null
      errors: Array<any>
    }
  }
}

const props = defineProps<{
  job: JobData | null
  isVisible: boolean
  canClose?: boolean
}>()

const emit = defineEmits(['close', 'retry'])

const progress = computed(() => props.job?.details?.progress || 0)

const isError = computed(
  () =>
    props.job?.status === 'failed' ||
    (props.job?.details?.errors && props.job?.details?.errors.length > 0)
)

const firstError = computed(() => {
  if (!props.job?.details?.errors) return null
  return props.job.details.errors.length > 0
    ? props.job.details.errors[0].error || props.job.details.errors[0]
    : null
})

const progressBarClass = computed(() => {
  if (isError.value) return 'bg-red-500'
  if (props.job?.step === 'completed_with_warnings') return 'bg-yellow-500'
  if (props.job?.step === 'completed') return 'bg-green-500'
  return ''
})

const formattedHistory = computed(() => {
  if (!props.job || !props.job.history) return []

  const currentJob = props.job // Create local reference to avoid null checks
  const currentStepIndex = currentJob.history.findIndex(
    (item) => item.step === currentJob.step
  )

  return currentJob.history.map((item, index) => {
    return {
      ...item,
      active: item.step === currentJob.step,
      completed: index < currentStepIndex || currentJob.step === 'completed'
    }
  })
})

const formatStepName = (step: string) => {
  if (!step) return ''

  // Handle special cases
  if (step === 'completed') return 'Completed'

  // Convert snake_case or camelCase to Title Case with spaces
  return step
    .replace(/_/g, ' ')
    .replace(/([A-Z])/g, ' $1')
    .replace(/^./, (str) => str.toUpperCase())
    .trim()
}

const formatTimestamp = (timestamp: string) => {
  if (!timestamp) return ''

  try {
    const date = new Date(timestamp)
    return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  } catch (e) {
    return timestamp
  }
}

const getStepIconClasses = (step: any) => {
  if (step.completed) return 'bg-primary border-primary text-primary-foreground'
  if (step.active) return 'border-primary text-primary'
  return 'border-border'
}

const onClose = () => {
  emit('close')
}

const onRetry = () => {
  emit('retry')
}
</script>

<style scoped>
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.3s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}
</style>

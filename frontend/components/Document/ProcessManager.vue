<template>
  <div>
    <!-- Processing Overlay -->
    <div v-if="showOverlay" class="fixed inset-0 bg-background/80 backdrop-blur-sm z-50 transition-all">
      <div class="fixed left-[50%] top-[50%] z-50 grid w-full max-w-lg translate-x-[-50%] translate-y-[-50%] gap-4 border bg-background p-6 shadow-lg duration-200 sm:rounded-lg">
        <div class="flex flex-col space-y-2 text-center sm:text-left">
          <h2 class="text-lg font-semibold">Processing Document</h2>
          <p class="text-sm text-muted-foreground">{{ documentTitle }} is being processed</p>
        </div>
        
        <div class="py-4">
          <ProcessingStatus 
            :status="processingJob?.status || 'processing'" 
            :progress="getProgressValue()" 
            :current-task="getCurrentTask()"
            :task-info="getTaskInfo()"
            :error="getErrorMessage()"
            :show-steps="true"
          />
        </div>
        
        <div class="flex flex-col-reverse sm:flex-row sm:justify-end sm:space-x-2">
          <Button variant="outline" @click="hideProcessingOverlay">Hide</Button>
          <Button variant="default" @click="hideProcessingOverlay" v-if="isCompleteOrFailed()">Close</Button>
          <Button variant="default" @click="retryProcessing" v-if="processingJob?.status === 'failed'">
            <LucideRotateCw class="mr-2 h-4 w-4" />
            Retry
          </Button>
        </div>
      </div>
    </div>
    
    <!-- Inline Status Component -->
    <ProcessingStatus
      v-if="status && !showOverlay"
      :status="status"
      :progress="progress"
      :current-task="currentTask"
      :task-info="taskInfo"
      :error="error"
      :compact="compact"
      :show-label="showLabel"
      :show-steps="showSteps"
      :show-actions="showActions"
      @retry="retryProcessing"
      @view-details="showProcessingOverlay()"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { Button } from '~/components/ui/button'
import { useDocumentStore } from '~/store/document'
import { LucideRotateCw } from 'lucide-vue-next'
import ProcessingStatus from './ProcessingStatus.vue'

// Define job data interface
interface TaskDetail {
  main_task: string;
  description: string;
  sub_step: string;
  sub_progress: number;
  updated_at: string;
}

interface TaskChain {
  progress: number;
  current_task: string | null;
  errors: Array<{task: string, error: string, timestamp: string}>;
  task_details?: TaskDetail;
}

interface BriefMetadata {
  task_chain?: TaskChain;
}

interface JobDetails {
  progress: number;
  brief_id: number;
  errors: Array<any>;
  error_message?: string;
  completed_at?: string;
}

interface JobData {
  status: string;
  step: string;
  message: string;
  human_readable_progress?: string;
  details: JobDetails;
  brief_metadata?: BriefMetadata;
}

const props = defineProps({
  documentId: {
    type: String,
    default: ''
  },
  documentTitle: {
    type: String,
    default: 'Document'
  },
  // For inline usage - these props control the inline status display
  status: {
    type: String,
    default: ''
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
    default: false
  },
  showActions: {
    type: Boolean,
    default: true
  }
})

const emit = defineEmits(['status-update', 'processing-complete', 'processing-failed'])

const documentStore = useDocumentStore()
const processingJob = ref<JobData | null>(null)
const pollingInterval = ref<NodeJS.Timeout | null>(null)
const showOverlay = ref(false)

// Start polling for document processing status
const startPolling = (documentId: string) => {
  console.log('[DEBUG] Starting polling for document:', documentId)
  if (pollingInterval.value) {
    clearInterval(pollingInterval.value)
  }
  
  // Initial fetch
  fetchProcessingStatus(documentId)
  
  // Setup interval for polling
  pollingInterval.value = setInterval(async () => {
    await fetchProcessingStatus(documentId)
    
    // Check if processing is complete
    if (processingJob.value && 
        (processingJob.value.status === 'completed' || 
         processingJob.value.status === 'failed')) {
      
      // Stop polling when processing is complete
      stopPolling()
      
      // Emit appropriate event
      if (processingJob.value.status === 'completed') {
        emit('processing-complete', processingJob.value)
      } else {
        emit('processing-failed', processingJob.value)
      }
      
      // Auto-hide overlay after delay if processing completed successfully
      if (processingJob.value.status === 'completed' && showOverlay.value) {
        setTimeout(() => {
          hideProcessingOverlay()
        }, 3000)
      }
    }
  }, 2000) as unknown as NodeJS.Timeout
}

// Stop polling
const stopPolling = () => {
  console.log('[DEBUG] Stopping polling')
  if (pollingInterval.value) {
    clearInterval(pollingInterval.value)
    pollingInterval.value = null
  }
}

// Fetch the current processing status
const fetchProcessingStatus = async (documentId: string) => {
  console.log('[DEBUG] Fetching processing status for document:', documentId)
  if (!documentId) return
  
  try {
    const response = await fetch(`/api/documents/${documentId}/processing-status`, {
      method: 'GET',
      headers: { 'Content-Type': 'application/json' }
    })
    
    if (response.ok) {
      const data = await response.json()
      console.log('[DEBUG] Processing status response:', data)
      processingJob.value = data
      
      // Emit status update event with data
      emit('status-update', data)
      
      // Check if processing is complete and handle it immediately
      if (data.status === 'completed' || data.status === 'failed') {
        console.log('[DEBUG] Processing completed with status:', data.status)
        
        // Stop polling when processing is complete
        stopPolling()
        
        // Emit appropriate event
        if (data.status === 'completed') {
          emit('processing-complete', data)
        } else {
          emit('processing-failed', data)
        }
        
        // Auto-hide overlay after delay if processing completed successfully
        if (data.status === 'completed') {
          setTimeout(() => {
            hideProcessingOverlay()
            // Force a page refresh to update the UI
            window.location.reload()
          }, 3000)
        }
      }
    } else {
      console.error('[DEBUG] Error fetching processing status, status:', response.status)
    }
  } catch (error) {
    console.error('[DEBUG] Error fetching processing status:', error)
  }
}

// Retry processing the document
const retryProcessing = async () => {
  if (!props.documentId) return
  
  try {
    const success = await documentStore.reprocessDocument(props.documentId)
    if (success) {
      // Reset state and start polling again
      processingJob.value = null
      showProcessingOverlay(false)
      startPolling(props.documentId)
    }
  } catch (error) {
    console.error('[DEBUG] Error retrying document processing:', error)
  }
}

// Show the processing overlay
const showProcessingOverlay = (autoStart = true) => {
  showOverlay.value = true
  if (autoStart && props.documentId && !pollingInterval.value) {
    startPolling(props.documentId)
  }
}

// Hide the processing overlay
const hideProcessingOverlay = () => {
  showOverlay.value = false
}

// Get progress value
const getProgressValue = () => {
  // Use the progress from the processing job, or fallback to props
  if (processingJob.value) {
    if (processingJob.value.brief_metadata?.task_chain?.progress) {
      return processingJob.value.brief_metadata.task_chain.progress
    }
    
    if (processingJob.value.details?.progress) {
      return processingJob.value.details.progress
    }
  }
  
  return props.progress || 0
}

// Get current task
const getCurrentTask = () => {
  // Use the current task from the processing job, or fallback to props
  if (processingJob.value) {
    if (processingJob.value.brief_metadata?.task_chain?.current_task) {
      return processingJob.value.brief_metadata.task_chain.current_task
    }
    
    if (processingJob.value.step) {
      return processingJob.value.step
    }
  }
  
  return props.currentTask || ''
}

// Get task info
const getTaskInfo = () => {
  // Use the task details from the processing job, or fallback to props
  if (processingJob.value && processingJob.value.brief_metadata?.task_chain?.task_details) {
    return processingJob.value.brief_metadata.task_chain.task_details
  }
  
  // If we have a human readable progress, create task details
  if (processingJob.value && processingJob.value.human_readable_progress) {
    return {
      description: processingJob.value.human_readable_progress
    }
  }
  
  return props.taskInfo || {}
}

// Get error message
const getErrorMessage = () => {
  // Use the error from the processing job, or fallback to props
  if (processingJob.value) {
    // Check for specific error message
    if (processingJob.value.details?.error_message) {
      return processingJob.value.details.error_message
    }
    
    // Check for errors array
    if (processingJob.value.brief_metadata?.task_chain?.errors && 
        processingJob.value.brief_metadata.task_chain.errors.length > 0) {
      return processingJob.value.brief_metadata.task_chain.errors[0].error
    }
  }
  
  return props.error || ''
}

// Check if the process is complete or failed
const isCompleteOrFailed = () => {
  if (!processingJob.value) return false
  return processingJob.value.status === 'completed' || processingJob.value.status === 'failed'
}

// Start polling when document ID changes
watch(() => props.documentId, (newId, oldId) => {
  if (newId && newId !== oldId) {
    stopPolling()
    if (showOverlay.value) {
      startPolling(newId)
    }
  }
})

// Cleanup on unmount
onUnmounted(() => {
  stopPolling()
})

// Make functions available for external components
defineExpose({
  startPolling,
  stopPolling,
  showProcessingOverlay,
  hideProcessingOverlay,
  retryProcessing,
  trackDocumentProcessing: (documentId: string) => {
    if (documentId) {
      startPolling(documentId)
    }
  }
})
</script> 
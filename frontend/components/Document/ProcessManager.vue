<template>
  <div>
    <!-- The component doesn't render anything by itself, it just manages the processing state -->
    <ProcessingOverlay 
      :job="processingJob"
      :is-visible="isProcessingOverlayVisible"
      :can-close="canCloseOverlay"
      @close="hideProcessingOverlay"
      @retry="retryProcessing"
    />
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted, watch } from 'vue'
import { useDocumentStore } from '~/store/document'
import { ProcessingOverlay } from '~/components/ui/processing'
import { useToast } from '~/components/ui/toast'

interface JobDetails {
  progress: number;
  brief_id: number;
  errors: Array<any>;
  completed_at?: string;
}

interface JobData {
  job_id: string;
  step: string;
  status: string;
  message: string;
  details: JobDetails;
  history: Array<{
    step: string;
    status: string;
    message: string;
    timestamp: string;
  }>;
  updated_at: string;
  brief_metadata: {
    title?: string;
    task_chain?: {
      progress: number;
      current_task: string | null;
      errors: Array<any>;
    };
  };
}

const props = defineProps<{
  documentId?: string
}>()

const documentStore = useDocumentStore()
const { toast } = useToast()

// State variables
const processingJob = ref<JobData | null>(null)
const isProcessingOverlayVisible = ref(false)
const canCloseOverlay = ref(true)
const pollingInterval = ref<NodeJS.Timeout | null>(null)

// Show the processing overlay
const showProcessingOverlay = (autoClose = true) => {
  console.log('[DEBUG] Showing processing overlay, autoClose:', autoClose)
  isProcessingOverlayVisible.value = true
  canCloseOverlay.value = autoClose
}

// Hide the processing overlay
const hideProcessingOverlay = () => {
  console.log('[DEBUG] Hiding processing overlay, canClose:', canCloseOverlay.value)
  if (!canCloseOverlay.value) return
  isProcessingOverlayVisible.value = false
  stopPolling()
}

// Start polling for status updates
const startPolling = async (documentId: string) => {
  console.log('[DEBUG] Starting polling for document:', documentId)
  if (!documentId || pollingInterval.value) return
  
  // Fetch the initial status
  await fetchProcessingStatus(documentId)
  
  // Setup the polling interval
  pollingInterval.value = setInterval(async () => {
    await fetchProcessingStatus(documentId)
    
    // Stop polling if the process is complete or failed
    if (
      processingJob.value?.step === 'completed' || 
      processingJob.value?.status === 'failed'
    ) {
      console.log('[DEBUG] Stopping polling, job completed or failed:', processingJob.value)
      stopPolling()
      
      // Auto-hide the overlay after a delay if it's not an error
      if (processingJob.value?.step === 'completed' && canCloseOverlay.value) {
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
    console.error('Error retrying document processing:', error)
    toast({
      title: 'Error',
      description: 'Failed to retry document processing',
      variant: 'destructive'
    })
  }
}

// Track document processing
const trackDocumentProcessing = (documentId: string) => {
  console.log('[DEBUG] Tracking document processing for document:', documentId)
  if (!documentId) return
  
  showProcessingOverlay()
  startPolling(documentId)
}

// Expose methods for parent components
defineExpose({
  trackDocumentProcessing,
  showProcessingOverlay,
  hideProcessingOverlay
})

// Clean up when the component is unmounted
onUnmounted(() => {
  stopPolling()
})
</script> 
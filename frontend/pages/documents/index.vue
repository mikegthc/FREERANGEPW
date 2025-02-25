<template>
  <div class="w-full px-4 py-10 max-w-7xl mx-auto">
    <div class="flex justify-between mb-6">
      <h1 class="text-2xl font-semibold">Documents</h1>
      <Button
        @click="showCreateDialog = true"
        v-if="!isLoading">
        Create Document
      </Button>
    </div>

    <DocumentsIndexDataTable v-if="!isLoading && documentsFetched" />
    <DocumentsIndexDataTableSkeleton v-else />

    <Dialog :open="showCreateDialog" @update:open="showCreateDialog = $event">
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Create Document</DialogTitle>
          <DialogDescription>
            Fill out the form below to create a new document.
          </DialogDescription>
        </DialogHeader>
        <DocumentsCreateForm @document-created="onDocumentCreated" />
      </DialogContent>
    </Dialog>
    
    <!-- Add ProcessManager for handling document processing UI -->
    <ProcessManager ref="processManager" />
    
    <!-- Debug button to test ProcessManager -->
    <div class="fixed bottom-4 right-4 z-50">
      <Button @click="testProcessManager" variant="outline" size="sm">
        Test Processing UI
      </Button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, defineComponent, computed, nextTick, watch } from 'vue'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription
} from '~/components/ui/dialog'
import { Button } from '~/components/ui/button'
import { useDocumentStore } from '~/store/document'
import DocumentsCreateForm from '~/components/Document/CreateForm.vue'
import DocumentsIndexDataTable from '~/components/Document/IndexDataTable.vue'
import DocumentsIndexDataTableSkeleton from '~/components/Document/IndexDataTableSkeleton.vue'
import { ProcessManager } from '~/components/Document'
import { useToast } from '~/components/ui/toast'

const { toast } = useToast()
const documentStore = useDocumentStore()
const showCreateDialog = ref(false)
const processManager = ref<InstanceType<typeof ProcessManager> | null>(null)

// Use computed properties to access the store state
const isLoading = computed(() => documentStore.isLoading)
const documentsFetched = computed(() => documentStore.documentsFetched)

// Test function to manually trigger the ProcessManager
const testProcessManager = () => {
  if (processManager.value) {
    toast({
      title: 'Testing ProcessManager',
      description: 'Showing processing UI'
    })
    processManager.value.showProcessingOverlay(true)
  } else {
    toast({
      title: 'Error',
      description: 'ProcessManager not initialized',
      variant: 'destructive'
    })
  }
}

// Handle document creation
const onDocumentCreated = (documentId: string) => {
  showCreateDialog.value = false
  // Refresh the documents list
  documentStore.fetchDocuments()
  
  // If we have a document ID and processManager is available, 
  // start tracking the processing
  if (documentId && processManager.value) {
    processManager.value.trackDocumentProcessing(documentId)
  }
}

// Make the processManager available to the window object for use by the DataTable component
onMounted(() => {
  nextTick(() => {
    if (window) {
      // Add type definition to avoid TypeScript errors
      interface CustomWindow extends Window {
        processManager?: InstanceType<typeof ProcessManager> | null
      }
      
      // Set global access to processManager
      (window as CustomWindow).processManager = processManager.value
      console.log('[DEBUG] ProcessManager exposed to window:', processManager.value)
    }
  })
})

// Watch for changes to the processManager ref and update the window reference
watch(processManager, (newVal) => {
  if (window && newVal) {
    (window as any).processManager = newVal
    console.log('[DEBUG] ProcessManager updated in window:', newVal)
  }
}, { immediate: true })
</script>

<style>
/* No styles needed */
</style> 
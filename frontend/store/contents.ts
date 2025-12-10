import { defineStore } from 'pinia'
import { useToast } from '~/components/ui/toast'
import type { ContentDocument } from '~/types/content'
import { DocumentService } from '~/services/documentService'

export const useContentsStore = defineStore('contents', () => {
  const { toast } = useToast()

  const contentDocuments = ref<ContentDocument[]>([])

  const documentFilterParameters = ref({
    skip: 0,
    limit: 15,
    filters: {}
  })

  const paginationStatus = ref({
    total: 15
  })

  const documentsFetched = ref(false)
  const isCreatingDocument = ref(false)
  const isLoading = ref(false)
  const pollingInterval = ref<NodeJS.Timeout | null>(null)
  const processingDocuments = ref<Set<string>>(new Set())

  // Document progress and task tracking for fake processing
  const documentProgress = ref<Record<string, number>>({})
  const documentTasks = ref<
    Record<
      string,
      {
        currentTask: string
        completedTasks: number
        totalTasks: number
      }
    >
  >({})

  const fetchContentDocuments = async ({
    pageIndex = 0,
    pageSize = 15,
    filters = {}
  }: {
    pageIndex?: number
    pageSize?: number
    filters?: Record<string, any>
  } = {}) => {
    isLoading.value = true
    const skip = pageIndex * pageSize
    const limit = pageSize

    documentFilterParameters.value = {
      limit,
      skip,
      filters
    }

    try {
      console.log(filters)
      const response = await DocumentService.fetchContentDocuments({
        limit,
        skip,
        ...filters
      })

      const docs = response.items
      const total = response.total
      paginationStatus.value.total = total

      if (Array.isArray(docs)) {
        // Preserve processing status for documents that are currently being processed
        const processingDocIds = new Set(processingDocuments.value)
        contentDocuments.value = docs.map((doc) => {
          const docId = doc.id.toString()
          // If this document is being processed, preserve its processing status
          if (processingDocIds.has(docId) && doc.status !== 'processing') {
            return { ...doc, status: 'processing' }
          }
          return doc
        })
      } else {
        console.error('[DEBUG] Unexpected response format:', response)
        contentDocuments.value = []
      }
    } catch (error) {
      console.error('[DEBUG] Error fetching documents:', error)
      contentDocuments.value = []
    } finally {
      isLoading.value = false
      documentsFetched.value = true
    }
  }

  const deleteContentDocument = async (id: number) => {
    try {
      await DocumentService.deleteContentDocument(id)
      return true
    } catch (error) {
      console.error('[DEBUG] Error deleting document:', error)
      return false
    }
  }

  // Fake processing simulation for content optimizer
  const startFakeProcessing = (documentId: string) => {
    const fakeTasks = [
      { name: 'Initializing', progress: 0, duration: 1000 },
      { name: 'Loading Content', progress: 20, duration: 1000 },
      { name: 'Analyzing Structure', progress: 40, duration: 1000 },
      { name: 'Generating Suggestions', progress: 70, duration: 1000 },
      { name: 'Finalizing', progress: 100, duration: 1000 }
    ]

    let currentTaskIndex = 0
    let docIndex = -1

    const updateProgress = () => {
      // Find document index each time in case the array was refreshed
      docIndex = contentDocuments.value.findIndex(
        (doc) => doc.id.toString() === documentId
      )

      if (currentTaskIndex < fakeTasks.length) {
        const task = fakeTasks[currentTaskIndex]

        // Update progress and task info
        documentProgress.value[documentId] = task.progress
        documentTasks.value[documentId] = {
          currentTask: task.name,
          completedTasks: currentTaskIndex,
          totalTasks: fakeTasks.length
        }

        // Update document status in store if document exists
        if (docIndex !== -1) {
          // Create a new array to ensure Vue reactivity
          contentDocuments.value = contentDocuments.value.map((doc, index) =>
            index === docIndex ? { ...doc, status: 'processing' } : doc
          )
        }

        currentTaskIndex++

        if (currentTaskIndex < fakeTasks.length) {
          // Continue to next task
          setTimeout(updateProgress, task.duration)
        } else {
          // Processing complete
          setTimeout(() => {
            // Find document index again in case it changed
            docIndex = contentDocuments.value.findIndex(
              (doc) => doc.id.toString() === documentId
            )

            documentProgress.value[documentId] = 100
            documentTasks.value[documentId] = {
              currentTask: '',
              completedTasks: fakeTasks.length,
              totalTasks: fakeTasks.length
            }

            // Update document status in store to 'draft' (completed)
            if (docIndex !== -1) {
              contentDocuments.value = contentDocuments.value.map(
                (doc, index) =>
                  index === docIndex ? { ...doc, status: 'draft' } : doc
              )
            }

            // Remove from processing queue
            processingDocuments.value.delete(documentId)

            // Show completion toast
            toast({
              title: 'Processing Complete',
              description: 'Content optimization has completed successfully',
              variant: 'default'
            })
          }, task.duration)
        }
      }
    }

    // Start the fake processing
    updateProgress()
  }

  // Handle content document creation - automatically start fake processing
  const handleContentDocumentCreated = async (
    document_id: string,
    with_brief: boolean = false
  ) => {
    console.log(
      `[DEBUG] Handling content document creation for ID: ${document_id}`
    )

    // Initialize task information for the new document
    documentTasks.value[document_id] = {
      currentTask: 'Initializing',
      completedTasks: 0,
      totalTasks: 5 // Shorter processing for content optimizer
    }
    documentProgress.value[document_id] = 0

    // Add to processing queue FIRST - this ensures fetchContentDocuments preserves the status
    processingDocuments.value.add(document_id)

    // Update document status if it exists in the list
    const docIndex = contentDocuments.value.findIndex(
      (doc) => doc.id.toString() === document_id
    )
    if (docIndex !== -1) {
      contentDocuments.value = contentDocuments.value.map((doc, index) =>
        index === docIndex ? { ...doc, status: 'processing' } : doc
      )
    }

    console.log('with_brief', with_brief)

    if (with_brief) {
      // Start fake processing simulation
      startFakeProcessing(document_id)
    } else {
      // Start fake processing simulation
      DocumentService.processContentDocument(Number(document_id))
    }
  }

  // Cleanup on component unmount
  onUnmounted(() => {
    // Clear any ongoing fake processing
    processingDocuments.value.clear()
  })

  return {
    contentDocuments,
    isLoading,
    paginationStatus,
    documentsFetched,
    documentFilterParameters,
    fetchContentDocuments,
    deleteContentDocument,
    documentProgress,
    documentTasks,
    handleContentDocumentCreated
  }
})

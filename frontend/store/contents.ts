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

  const highestCompletedTasksCount = ref<Record<string, number>>({})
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

        console.log('Content Documents', contentDocuments.value)
        contentDocuments.value.forEach((doc) => {
          const docId = doc.id.toString()

          if (doc.status === 'initialized') {
            DocumentService.processContentDocument(Number(doc.id))
            documentTasks.value[doc.id] = {
              currentTask: 'Initializing',
              completedTasks: 0,
              totalTasks: 5 // Shorter processing for content optimizer
            }
            documentProgress.value[doc.id] = 0

            // Add to processing queue FIRST - this ensures fetchContentDocuments preserves the status
            processingDocuments.value.add(doc.id.toString())
          }
        })

        // Start polling if there are processing documents
        if (processingDocuments.value.size > 0) {
          startPolling()
        }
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

  // Start polling for document updates
  const startPolling = () => {
    if (pollingInterval.value) return

    console.log('[DEBUG] Starting polling for document updates')
    pollingInterval.value = setInterval(async () => {
      if (processingDocuments.value.size > 0) {
        console.log(
          '[DEBUG] Polling for updates on documents:',
          Array.from(processingDocuments.value)
        )

        // Check each processing document
        for (const docId of processingDocuments.value) {
          try {
            const status = await getProcessingStatus(docId)

            if (status) {
              // Update document status in the store
              const docIndex = contentDocuments.value.findIndex(
                (d) => d.id.toString() === docId
              )
              if (docIndex !== -1) {
                // Extract task information
                const taskInfo = extractTaskInfo(status, docId)

                // Update progress and task info in reactive refs
                documentProgress.value[docId] = status.progress || 0
                documentTasks.value[docId] = taskInfo

                // Determine the document status to set
                // If API returns "completed" or "completed_with_warnings", set to "draft"
                let documentStatus = status.status
                if (
                  status.status === 'completed' ||
                  status.status === 'completed_with_warnings'
                ) {
                  documentStatus = 'draft'
                }

                // Update document status in the store
                // Create a new array to ensure Vue reactivity
                contentDocuments.value = contentDocuments.value.map(
                  (doc, index) =>
                    index === docIndex
                      ? {
                          ...doc,
                          status: documentStatus,
                          analysis_metadata:
                            status.status === 'failed' &&
                            status.errors.length > 0
                              ? {
                                  process_error:
                                    status.errors[status.errors.length - 1]
                                      .error
                                }
                              : undefined,
                          brief_metadata: {
                            ...doc.brief_metadata,
                            processing_progress: status.progress,
                            current_task: status.current_task
                          } as BriefMetadata
                        }
                      : doc
                )

                // Remove from polling if complete or failed
                // Check the API status (not the document status) to determine if processing is done
                if (
                  status.status === 'completed' ||
                  status.status === 'completed_with_warnings' ||
                  status.status === 'failed'
                ) {
                  removeFromPolling(docId)

                  // Show appropriate toast based on status
                  if (status.status === 'failed' && status.errors.length > 0) {
                    const latestError = status.errors[status.errors.length - 1]
                    toast({
                      title: 'Processing Error',
                      description: `${latestError.error}`,
                      variant: 'destructive',
                      duration: 5000
                    })
                  } else if (
                    status.status === 'completed' ||
                    status.status === 'completed_with_warnings'
                  ) {
                    toast({
                      title: 'Processing Complete',
                      description: `${
                        contentDocuments.value[docIndex].title || 'Document'
                      } processing has completed`,
                      duration: 5000
                    })
                  }
                }
              }
            }
          } catch (error) {
            console.error(
              `[DEBUG] Error checking status for document ${docId}:`,
              error
            )
          }
        }

        // If no more processing documents, stop polling
        if (processingDocuments.value.size === 0) {
          stopPolling()
        }
      } else {
        stopPolling()
      }
    }, 5000) // Poll every 5 seconds
  }

  // Stop polling
  const stopPolling = () => {
    if (pollingInterval.value) {
      clearInterval(pollingInterval.value)
      pollingInterval.value = null
      processingDocuments.value.clear()
    }
  }

  // Add new function to get processing status
  const getProcessingStatus = async (
    documentId: string
  ): Promise<ProcessingStatus | null> => {
    try {
      const response = await DocumentService.processingStatusContentDocument(
        documentId
      )

      if (!response) return null

      // Process the response data to return a standardized format
      return {
        status: response.status || 'unknown',
        progress: response.progress || 0,
        current_task: response.current_task || null,
        errors: response.errors || [],
        tasks: response.tasks || {},
        started_at: response.started_at || null,
        completed_at: response.completed_at || null,
        // Log the received task data to help with debugging
        ...(window.location.hostname === 'localhost'
          ? { debug_data: JSON.stringify(response).substring(0, 500) }
          : {})
      }
    } catch (error) {
      console.error('Error fetching processing status:', error)
      return null
    }
  }

  // Helper function to extract task information from status
  const extractTaskInfo = (
    status: ProcessingStatus,
    docId: string
  ): { currentTask: string; completedTasks: number; totalTasks: number } => {
    let currentTask = status.current_task || ''
    let completedTasks = 0
    const totalTasks = 7 // Fixed core task count

    // Process task information from the response
    if (status.tasks) {
      // Count completed tasks properly
      completedTasks = 0
      // Filter to only count core tasks (excluding background tasks)
      const coreTaskNames = Object.keys(status.tasks).filter(
        (name) => !['attach_sections', 'page_performance'].includes(name)
      )

      for (const taskName of coreTaskNames) {
        const taskInfo = status.tasks[taskName]
        if (taskInfo.completed || taskInfo.status === 'completed') {
          completedTasks++
        }
      }

      // Check if we've seen a higher completed count for this document before
      // This prevents the count from going backward
      if (
        !highestCompletedTasksCount.value[docId] ||
        completedTasks > highestCompletedTasksCount.value[docId]
      ) {
        highestCompletedTasksCount.value[docId] = completedTasks
      } else {
        // Use the highest count we've seen so far to prevent going backward
        completedTasks = highestCompletedTasksCount.value[docId]
      }

      // If no current task is specified but we have tasks, find an in-progress task
      if (!currentTask) {
        for (const [taskName, taskInfo] of Object.entries(status.tasks)) {
          // Skip background tasks
          if (['attach_sections', 'page_performance'].includes(taskName)) {
            continue
          }

          if (
            taskInfo.status === 'running' ||
            (!taskInfo.completed &&
              taskInfo.started_at &&
              !taskInfo.completed_at)
          ) {
            currentTask = taskName
            break
          }
        }

        // If we still don't have a current task but some tasks aren't complete,
        // find the first non-completed task
        if (!currentTask && completedTasks < 7) {
          for (const [taskName, taskInfo] of Object.entries(status.tasks)) {
            if (
              !['attach_sections', 'page_performance'].includes(taskName) &&
              !taskInfo.completed &&
              taskInfo.status !== 'completed'
            ) {
              currentTask = taskName
              break
            }
          }
        }
      }

      // Format task name for display (convert snake_case to Title Case)
      if (currentTask) {
        currentTask = currentTask
          .split('_')
          .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
          .join(' ')
      }
    }

    return { currentTask, completedTasks, totalTasks }
  }

  // Remove document from polling
  const removeFromPolling = (documentId: string) => {
    processingDocuments.value.delete(documentId)
    if (processingDocuments.value.size === 0) {
      stopPolling()
    }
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

    DocumentService.processContentDocument(Number(document_id))
    if (with_brief) {
      // Start fake processing simulation
      startFakeProcessing(document_id)
    } else {
      // Start fake processing simulation

      startPolling()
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

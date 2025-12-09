import { use } from 'marked'
import { defineStore } from 'pinia'
import { useToast } from '~/components/ui/toast'
import type { Document } from '~/types/document'
import { useApi } from '~/composables/useApi'
import { DocumentService } from '~/services/documentService'

export interface DocumentItem {
  id: number | string
  url: string
  name?: string
  focus_keyword: string
  page_type: string
  country: string
  language: string
  tenant_id: number
  section_text?: string
  ranking?: number
  deleted?: boolean
  deleted_at?: string | null
}

export interface DocumentCreateParams {
  url: string
  title?: string
  focus_keyword: string
  page_type: string
  country: string
  language: string
  tenant_id?: number
}

interface DocumentCreateResponse {
  id: number
}

interface DeleteDocumentResponse {
  message: string
}

interface TaskChainState {
  tasks: Record<
    string,
    {
      completed: boolean
      started_at?: string
      completed_at?: string
      status?: string
    }
  >
  errors: Array<{
    task: string
    error: string
    timestamp: string
  }>
  progress: number
  current_task: string | null
  started_at: string
  updated_at: string
}

interface ProcessingStatus {
  status: string
  progress: number
  current_task: string | null
  errors: Array<{ task: string; error: string; timestamp: string }>
  warnings?: Array<{ task: string; error: string; timestamp: string }>
  tasks?: Record<
    string,
    {
      completed: boolean
      started_at?: string
      completed_at?: string
      status?: string
    }
  >
  started_at?: string | null
  completed_at?: string | null
}

interface BriefMetadata {
  competitors?: string[]
  completed_at?: string
  serp_results?: number
  content_goals?: string[]
  target_region?: string
  market_segment?: string
  processing_time?: number
  target_audience?: string
  created_by_name?: string
  processing_progress?: number
  current_task?: string | null
  task_chain?: TaskChainState
}

interface Tenant {
  id: number
  description: string
  domain: string
  name: string
  selected: boolean
}

export const useDocumentStore = defineStore('documents', () => {
  const { toast } = useToast()

  const documents = ref<Document[]>([])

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

  // Document progress and task tracking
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
  const highestCompletedTasksCount = ref<Record<string, number>>({})

  const config = useRuntimeConfig()
  const api = useApi()

  const tenants = ref<Tenant[]>([])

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
              const docIndex = documents.value.findIndex(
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
                documents.value = documents.value.map((doc, index) =>
                  index === docIndex
                    ? {
                        ...doc,
                        status: documentStatus,
                        analysis_metadata:
                          status.status === 'failed' && status.errors.length > 0
                            ? {
                                process_error:
                                  status.errors[status.errors.length - 1].error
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
                        documents.value[docIndex].title || 'Document'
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

  // Add document to polling
  const addToPolling = (documentId: string) => {
    console.log(`[DEBUG] Adding document ${documentId} to polling queue`)
    processingDocuments.value.add(documentId)
    startPolling() // Make sure polling is active
  }

  // Remove document from polling
  const removeFromPolling = (documentId: string) => {
    processingDocuments.value.delete(documentId)
    if (processingDocuments.value.size === 0) {
      stopPolling()
    }
  }

  const fetchDocuments = async ({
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
      const response = await DocumentService.fetchDocuments({
        limit,
        skip,
        ...filters
      })

      const docs = response.items
      const total = response.total
      paginationStatus.value.total = total

      if (Array.isArray(docs)) {
        documents.value = docs.map((doc: any) => ({
          id: doc.id.toString(),
          title: doc.title,
          url: doc.url,
          focus_keyword: doc.focus_keyword,
          page_type:
            doc.analysis_metadata?.market_segment?.toLowerCase() || 'advisory',
          country: doc.country,
          language: doc.language,
          created_at: doc.created_at,
          updated_at: doc.updated_at,
          tenant_id: doc.tenant_id,
          description: doc.description,
          project_id: doc.project_id,
          status: doc.status,
          priority: doc.priority,
          analysis_metadata: doc.analysis_metadata,
          is_deleted: doc.is_deleted,
          created_by_name: doc.created_by_name,
          tracked_page_url: doc.tracked_page_url
        }))

        // Update processing status and initialize progress/task tracking
        documents.value.forEach((doc) => {
          const docId = doc.id.toString()

          // Initialize progress based on brief_metadata if available
          let progress = 0
          if (doc.brief_metadata) {
            const metadata = doc.brief_metadata as any
            if (metadata.processing_progress) {
              progress = metadata.processing_progress
            }
          }
          documentProgress.value[docId] = progress

          // Initialize task information
          let currentTask = ''
          let completedTasks = 0
          const totalTasks = 7 // Always use 7 as the fixed core task count

          // Initialize highest completed task count
          if (!highestCompletedTasksCount.value[docId]) {
            highestCompletedTasksCount.value[docId] = completedTasks
          }

          // Store task information for display
          documentTasks.value[docId] = {
            currentTask,
            completedTasks,
            totalTasks
          }

          if (doc.status === 'processing' || doc.status === 'running') {
            processingDocuments.value.add(docId)
          } else if (processingDocuments.value.has(docId)) {
            removeFromPolling(docId)
            // Note: Documents with status "completed" from API should already be set to "draft"
            // by the polling logic, so we check for "draft" here
            const message =
              doc.status === 'draft'
                ? 'Document processing completed successfully'
                : 'Document processing failed'
            const variant = doc.status === 'draft' ? 'default' : 'destructive'
            toast({
              title: doc.status === 'draft' ? 'Success' : 'Error',
              description: message,
              variant
            })
          }
        })

        // Start polling if there are processing documents
        if (processingDocuments.value.size > 0) {
          startPolling()
        }
      } else {
        console.error('[DEBUG] Unexpected response format:', response)
        documents.value = []
      }
    } catch (error) {
      console.error('[DEBUG] Error fetching documents:', error)
      documents.value = []
    } finally {
      isLoading.value = false
      documentsFetched.value = true
    }
  }

  const getDocument = async (document_id: string) => {
    console.log('[DEBUG] Getting document:', document_id)
    try {
      const data: any = await DocumentService.fetchDocument(document_id)
      console.log('[DEBUG] Store getDocument response:', data)
      if (data) {
        // Handle both id and _id for backward compatibility
        const docId = data.id || data._id
        return {
          ...data,
          id: docId?.toString() || ''
        }
      }
      console.warn('[DEBUG] No data returned from API')
      return null
    } catch (error: any) {
      console.error(
        '[DEBUG] Error fetching document:',
        error?.data?.detail || error
      )
      throw error
    }
  }

  const createDocument = async (document: DocumentCreateParams) => {
    console.log('[DEBUG] Starting document creation')
    isCreatingDocument.value = true
    try {
      console.log('[DEBUG] Sending POST request')
      const response = (await $fetch(`api/documents`, {
        method: 'POST',
        body: document,
        headers: {
          'Content-Type': 'application/json'
        }
      })) as DocumentCreateResponse

      console.log('[DEBUG] Create response:', response)
      if (response.id) {
        // Then fetch fresh data from server
        console.log('[DEBUG] Fetching updated document list')
        await fetchDocuments()
        return response.id
      }
      return null
    } catch (error) {
      console.error('[DEBUG] Error creating document:', error)
      throw error
    } finally {
      console.log('[DEBUG] Finishing document creation')
      isCreatingDocument.value = false
    }
  }

  const deleteDocument = async (id: string) => {
    try {
      await $fetch(`/api/documents/${id}`, {
        method: 'DELETE'
      })
      return true
    } catch (error) {
      console.error('[DEBUG] Error deleting document:', error)
      return false
    }
  }

  const getDocumentOverview = async (document_id: string) => {
    const data: any = await $fetch(`/api/documents/${document_id}/overview`, {
      method: 'GET',
      headers: { 'Content-Type': 'application/json' },
      retry: 0,
      async onResponseError({ request, response, options }) {
        // Log error
        if (response._data && response._data.detail) {
          toast({
            description: response._data.detail,
            variant: 'destructive'
          })
        }
      }
    }).catch((error) => {
      console.log('Error fetching document overview', error)
    })

    if (data) {
      return { data, error: false }
    } else {
      return { data, error: true }
    }
  }

  const getDocumentPerformance = async (document_id: string) => {
    const data: any = await $fetch(
      `/api/documents/${document_id}/performance`,
      {
        method: 'GET',
        headers: { 'Content-Type': 'application/json' },
        retry: 0,
        async onResponseError({ request, response, options }) {
          // Log error
          if (response._data && response._data.detail) {
            toast({
              description: response._data.detail,
              variant: 'destructive'
            })
          }
        }
      }
    ).catch((error) => {
      console.log('Error fetching document overview', error)
    })

    if (data) {
      return { data, error: false }
    } else {
      return { data, error: true }
    }
  }

  const getDocumentKeywordAnalysis = async (document_id: string) => {
    const data: any = await $fetch(
      `/api/documents/${document_id}/keyword_analysis`,
      {
        method: 'GET',
        headers: { 'Content-Type': 'application/json' },
        retry: 0,
        async onResponseError({ request, response, options }) {
          // Log error
          if (response._data && response._data.detail) {
            toast({
              description: response._data.detail,
              variant: 'destructive'
            })
          }
        }
      }
    ).catch((error) => {
      console.log('Error fetching document overview', error)
    })

    if (data) {
      return { data, error: false }
    } else {
      return { data, error: true }
    }
  }

  const getDocumentMetadata = async (document_id: string) => {
    const data: any = await $fetch(`/api/documents/${document_id}/metadata`, {
      method: 'GET',
      headers: { 'Content-Type': 'application/json' },
      retry: 0,
      async onResponseError({ request, response, options }) {
        // Log error
        if (response._data && response._data.detail) {
          toast({
            description: response._data.detail,
            variant: 'destructive'
          })
        }
      }
    }).catch((error) => {
      console.log('Error fetching document overview', error)
    })

    if (data) {
      return { data, error: false }
    } else {
      return { data, error: true }
    }
  }

  const getDocumentCompetitorAnalysis = async (document_id: string) => {
    const data: any = await $fetch(
      `/api/documents/${document_id}/competitor_analysis`,
      {
        method: 'GET',
        headers: { 'Content-Type': 'application/json' },
        retry: 0,
        async onResponseError({ request, response, options }) {
          // Log error
          if (response._data && response._data.detail) {
            toast({
              description: response._data.detail,
              variant: 'destructive'
            })
          }
        }
      }
    ).catch((error) => {
      console.log('Error fetching document overview', error)
    })

    if (data) {
      return { data, error: false }
    } else {
      return { data, error: true }
    }
  }

  const getDocumentContentAnalysis = async (document_id: string) => {
    const data: any = await $fetch(
      `/api/documents/${document_id}/content_analysis`,
      {
        method: 'GET',
        headers: { 'Content-Type': 'application/json' },
        retry: 0,
        async onResponseError({ request, response, options }) {
          // Log error
          if (response._data && response._data.detail) {
            toast({
              description: response._data.detail,
              variant: 'destructive'
            })
          }
        }
      }
    ).catch((error) => {
      console.log('Error fetching document overview', error)
    })

    if (data) {
      return { data, error: false }
    } else {
      return { data, error: true }
    }
  }

  const getDocumentSEOStructure = async (document_id: string) => {
    const data: any = await $fetch(
      `/api/documents/${document_id}/seo_structure`,
      {
        method: 'GET',
        headers: { 'Content-Type': 'application/json' },
        retry: 0,
        async onResponseError({ request, response, options }) {
          // Log error
          if (response._data && response._data.detail) {
            toast({
              description: response._data.detail,
              variant: 'destructive'
            })
          }
        }
      }
    ).catch((error) => {
      console.log('Error fetching document overview', error)
    })

    if (data) {
      return { data, error: false }
    } else {
      return { data, error: true }
    }
  }

  const updateSectionText = async (
    document_id: string,
    section_text: string,
    section: string
  ) => {
    const data: any = await $fetch(
      `/api/documents/${document_id}/section_text`,
      {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: { text: section_text, section }
      }
    )

    if (data && data.id) {
      return true
    }
    return false
  }

  const updateSectionDisplay = async (
    document_id: string,
    status: boolean,
    section: string
  ) => {
    const data: any = await $fetch(
      `/api/documents/${document_id}/section_display`,
      {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: { status, section }
      }
    )

    if (data && data.id) {
      return true
    }
    return false
  }

  const updateScoring = async (
    document_id: string,
    scoreConstants: number[]
  ) => {
    console.log(scoreConstants)
    const data: any = await $fetch(`/api/documents/${document_id}/metadata`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: {
        keyword_scoring_weights: [
          scoreConstants.intent / 100,
          scoreConstants.volume / 100,
          scoreConstants.gap / 100,
          scoreConstants.similarity / 100,
          scoreConstants.difficulty / 100
        ]
      }
    })

    if (data && data.id) {
      return true
    }
    return false
  }

  const recalculatePlacements = async (document_id: string) => {
    try {
      const response = await $fetch(
        `/api/documents/${document_id}/recalculate_placements`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' }
        }
      )

      if (response) {
        toast({
          title: 'Success',
          description: 'Keyword placement recalculation has been started',
          duration: 3000
        })
        return true
      }
      return false
    } catch (error) {
      console.error('Error recalculating placements:', error)
      toast({
        title: 'Error',
        description: 'Failed to recalculate keyword placements',
        variant: 'destructive',
        duration: 3000
      })
      return false
    }
  }

  const processDocument = async (document_id: string) => {
    console.log(`[DEBUG] Starting document processing for ID: ${document_id}`)
    try {
      const response = await api.processDocument(document_id)

      if (response) {
        // Find the document in the store and update its status
        const docIndex = documents.value.findIndex(
          (d) => d.id.toString() === document_id
        )
        if (docIndex !== -1) {
          // Create a new array to ensure Vue reactivity
          documents.value = documents.value.map((doc, index) =>
            index === docIndex ? { ...doc, status: 'processing' } : doc
          )

          // Initialize progress and task tracking
          documentProgress.value[document_id] = 0
          documentTasks.value[document_id] = {
            currentTask: 'initializing',
            completedTasks: 0,
            totalTasks: 7
          }
          highestCompletedTasksCount.value[document_id] = 0

          // Add to polling to track progress
          addToPolling(document_id)
        }

        return true
      }
      return false
    } catch (error) {
      console.error('Error processing document:', error)
      toast({
        title: 'Error',
        description: 'Failed to start document processing',
        variant: 'destructive',
        duration: 3000
      })
      return false
    }
  }

  const reprocessDocument = async (document_id: string) => {
    try {
      const response = await api.reprocessDocument(document_id)

      if (response) {
        // Find the document in the store and update its status
        const docIndex = documents.value.findIndex(
          (d) => d.id.toString() === document_id
        )
        if (docIndex !== -1) {
          // Create a new array to ensure Vue reactivity
          documents.value = documents.value.map((doc, index) => {
            if (index === docIndex) {
              // Reset any existing progress data in brief_metadata
              const briefMetadata = doc.brief_metadata
                ? {
                    ...doc.brief_metadata,
                    processing_progress: 0,
                    current_task: 'initializing',
                    task_chain: undefined // Clear any existing task chain
                  }
                : undefined

              return {
                ...doc,
                status: 'processing',
                brief_metadata: briefMetadata as BriefMetadata
              }
            }
            return doc
          })

          // Reset progress and task tracking
          documentProgress.value[document_id] = 0
          documentTasks.value[document_id] = {
            currentTask: 'initializing',
            completedTasks: 0,
            totalTasks: 7
          }
          highestCompletedTasksCount.value[document_id] = 0

          // Add to polling to track progress
          addToPolling(document_id)
        }

        return true
      }
      return false
    } catch (error) {
      console.error('Error reprocessing document:', error)
      toast({
        title: 'Error',
        description: 'Failed to start document reprocessing',
        variant: 'destructive',
        duration: 3000
      })
      return false
    }
  }

  // Add new function to get processing status
  const getProcessingStatus = async (
    documentId: string
  ): Promise<ProcessingStatus | null> => {
    try {
      const response = await api.getProcessingStatus(documentId)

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

  // Fetch tenants from API
  async function fetchTenants() {
    try {
      const response = await fetch('/api/seo/tenant-users')

      if (!response.ok) {
        throw new Error('Failed to fetch tenants')
      }

      const data = await response.json()
      tenants.value = data
    } catch (error) {
      console.error('Error fetching tenants:', error)
      toast({
        title: 'Error',
        description: 'Failed to load tenant data',
        variant: 'destructive'
      })
    }
  }

  // Get content document
  const getContentDocument = async (document_id: string) => {
    console.log('[DEBUG] Getting document:', document_id)
    try {
      const data: any = await $fetch(
        `/api/content-optimizations/${document_id}`,
        {
          method: 'GET',
          headers: { 'Content-Type': 'application/json' }
        }
      )
      console.log('[DEBUG] Store getDocument response:', data)
      if (data) {
        // Handle both id and _id for backward compatibility
        const docId = data.id || data._id
        return {
          ...data,
          id: docId?.toString() || ''
        }
      }
      console.warn('[DEBUG] No data returned from API')
      return null
    } catch (error: any) {
      console.error(
        '[DEBUG] Error fetching document:',
        error?.data?.detail || error
      )
      throw error
    }
  }

  // Get content document page contents
  const getContentDocumentPageContents = async (document_id: string) => {
    console.log('[DEBUG] Getting document:', document_id)
    try {
      const data: any = await $fetch(
        `/api/content-optimizations/${document_id}/page_contents`,
        {
          method: 'GET',
          headers: { 'Content-Type': 'application/json' }
        }
      )
      return data
    } catch (error: any) {
      console.error(
        '[DEBUG] Error fetching document:',
        error?.data?.detail || error
      )
      throw error
    }
  }

  // Initialize polling - checks for processing documents and starts polling
  const initializePolling = () => {
    // Check all documents and add processing ones to polling
    documents.value.forEach((doc) => {
      if (doc.status === 'processing' || doc.status === 'running') {
        const docId = doc.id.toString()
        if (!processingDocuments.value.has(docId)) {
          addToPolling(docId)
        }
      }
    })
  }

  // Handle document creation - automatically start processing and polling
  const handleDocumentCreated = async (document_id: string) => {
    console.log(`[DEBUG] Handling document creation for ID: ${document_id}`)

    // Initialize task information for the new document
    documentTasks.value[document_id] = {
      currentTask: 'initializing',
      completedTasks: 0,
      totalTasks: 7
    }
    documentProgress.value[document_id] = 0
    highestCompletedTasksCount.value[document_id] = 0

    // Add to processing queue
    addToPolling(document_id)

    // Automatically trigger processing for the new document
    try {
      console.log(
        `[DEBUG] Automatically triggering processing for new document ${document_id}`
      )
      const success = await processDocument(document_id)
      if (success) {
        console.log(
          `[DEBUG] Processing successfully triggered for document ${document_id}`
        )
      } else {
        console.error(
          `[DEBUG] Failed to trigger processing for document ${document_id}`
        )
        toast({
          title: 'Warning',
          description:
            'Document created but processing could not be started automatically',
          variant: 'destructive'
        })
      }
    } catch (error) {
      console.error(
        `[DEBUG] Error triggering processing for document ${document_id}:`,
        error
      )
      toast({
        title: 'Error',
        description:
          'Document created but an error occurred when starting processing',
        variant: 'destructive'
      })
    }
  }

  // Cleanup on component unmount
  onUnmounted(() => {
    stopPolling()
  })

  return {
    documents,
    tenants,
    paginationStatus,
    documentFilterParameters,
    isLoading,
    documentsFetched,
    isCreatingDocument,
    fetchDocuments,
    getDocument,
    createDocument,
    deleteDocument,
    processDocument,
    reprocessDocument,
    updateSectionText,
    updateSectionDisplay,
    recalculatePlacements,
    getDocumentOverview,
    getDocumentPerformance,
    getDocumentKeywordAnalysis,
    getDocumentMetadata,
    getDocumentCompetitorAnalysis,
    getDocumentContentAnalysis,
    getDocumentSEOStructure,
    updateScoring,
    processingDocuments,
    getProcessingStatus,
    fetchTenants,
    documentProgress,
    documentTasks,
    initializePolling,
    handleDocumentCreated,
    startPolling,
    stopPolling
  }
})

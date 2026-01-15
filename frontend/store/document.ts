import { defineStore } from 'pinia'
import { useToast } from '~/components/ui/toast'
import type { Document } from '~/types/document'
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
        })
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
        updateDocument(document_id, { status: 'processing' })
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

  const updateDocument = async (
    document_id: string,
    updates: Partial<Document>
  ) => {
    console.log(document_id)
    // Find the document in the store and update specified fields
    const docIndex = documents.value.findIndex(
      (d) => d.id.toString() === document_id
    )
    if (docIndex !== -1) {
      documents.value = documents.value.map((doc, index) =>
        index === docIndex ? { ...doc, ...updates } : doc
      )
    }
  }

  // Handle document creation - automatically start processing and polling
  const handleDocumentCreated = async (document_id: string) => {
    console.log(`[DEBUG] Handling document creation for ID: ${document_id}`)

    // Automatically trigger processing for the new document
    try {
      console.log(
        `[DEBUG] Automatically triggering processing for new document ${document_id}`
      )
      /*const success = await processDocument(document_id)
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
      }*/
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
    updateDocument,
    processDocument,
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
    fetchTenants,
    handleDocumentCreated
  }
})

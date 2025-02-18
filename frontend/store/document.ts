import { use } from 'marked'
import { defineStore } from 'pinia'
import { useToast } from '~/components/ui/toast'

export interface DocumentItem {
  id: number | string
  url: string
  name?: string
  keyword: string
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
  name?: string
  keyword: string
  page_type: string
  country: string
  language: string
  tenant_id: number
}

interface DocumentCreateResponse {
  id: string
}

interface DeleteDocumentResponse {
  message: string
}

export const useDocumentStore = defineStore('documents', () => {
  const { toast } = useToast()

  const documents = ref<DocumentItem[]>([])
  const documentsFetched = ref(false)
  const isCreatingDocument = ref(false)
  const isLoading = ref(false)

  const fetchDocuments = async () => {
    isLoading.value = true
    try {
      const data = await $fetch('/api/documents', {
        method: 'GET',
        headers: { 'Content-Type': 'application/json' }
      })

      console.log('[DEBUG] fetchDocuments response:', data)

      if (Array.isArray(data)) {
        // Sort documents by creation date (newest first)
        const sortedData = [...data].reverse().sort((a, b) => {
          const dateA = a.created_at ? new Date(a.created_at) : new Date(0)
          const dateB = b.created_at ? new Date(b.created_at) : new Date(0)
          return dateB.getTime() - dateA.getTime()
        })

        documents.value = sortedData.map((doc: DocumentItem) => ({
          ...doc,
          id: doc.id?.toString() || ''
        }))
        console.log('[DEBUG] Processed documents:', documents.value)
      } else {
        console.error('[DEBUG] Unexpected response format:', data)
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
      const data: any = await $fetch(`/api/documents/${document_id}`, {
        method: 'GET',
        headers: { 'Content-Type': 'application/json' }
      })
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
      const response = (await $fetch('/api/documents', {
        method: 'POST',
        body: document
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
      const response = (await $fetch(`/api/documents/${id}`, {
        method: 'DELETE',
        headers: { 'Content-Type': 'application/json' }
      })) as DeleteDocumentResponse
      return response && response.message === 'success'
    } catch (error) {
      console.error('Error deleting document:', error)
      throw error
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

  const recalculatePlacements = async (document_id: string) => {
    try {
      const data: any = await $fetch(
        `/api/documents/${document_id}/recalculate_placements`,
        {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' }
        }
      )
      return data
    } catch (error) {
      return false
    }
  }

  return {
    fetchDocuments,
    documentsFetched,
    getDocument,
    getDocumentOverview,
    getDocumentPerformance,
    getDocumentKeywordAnalysis,
    getDocumentCompetitorAnalysis,
    getDocumentContentAnalysis,
    getDocumentSEOStructure,
    createDocument,
    deleteDocument,
    updateSectionText,
    updateSectionDisplay,
    recalculatePlacements,
    documents,
    isCreatingDocument,
    isLoading
  }
})

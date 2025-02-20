import { use } from 'marked'
import { defineStore } from 'pinia'
import { useToast } from '~/components/ui/toast'
import type { Document } from '~/types/document'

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

  const documents = ref<Document[]>([])
  const documentsFetched = ref(false)
  const isCreatingDocument = ref(false)
  const isLoading = ref(false)
  const config = useRuntimeConfig()

  const auth_token = useCookie('auth_token')

  const fetchDocuments = async () => {
    isLoading.value = true
    try {
      const data = await $fetch('/api/documents', {
        method: 'GET',
        headers: { 'Content-Type': 'application/json' }
      })

      if (Array.isArray(data)) {
        // Sort documents by creation date (newest first)
        const sortedData = [...data].sort((a, b) => {
          const dateA = a.created_at ? new Date(a.created_at) : new Date(0)
          const dateB = b.created_at ? new Date(b.created_at) : new Date(0)
          return dateB.getTime() - dateA.getTime()
        })

        documents.value = sortedData.map((doc: any) => ({
          id: doc.id.toString(),
          title: doc.title,
          url: doc.url,
          focus_keyword: doc.focus_keyword,
          page_type:
            doc.brief_metadata?.market_segment?.toLowerCase() || 'advisory',
          country: doc.country,
          language: doc.language,
          created_at: doc.created_at,
          tenant_id: doc.tenant_id,
          description: doc.description,
          status: doc.status,
          priority: doc.priority,
          brief_metadata: doc.brief_metadata,
          is_deleted: doc.is_deleted,
          created_by_name: doc.created_by_name,
          tracked_page_url: doc.tracked_page_url
        }))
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
      console.log(auth_token)
      console.log(auth_token.value)
      const response = (await $fetch(
        `${config.public.backendUrl}/api/v1/seo/briefs`,
        {
          method: 'POST',
          body: {
            tenant_id: 5,
            title: 'Test',
            description: 'test',
            status: 'draft',
            priority: 1,
            due_date: '2025-02-20T13:12:46.732Z',
            focus_keyword: 'schadenmelden',
            brief_metadata: {},
            assigned_to_id: 0,
            country: 'DE',
            language: 'DE',
            url: 'https://www.allianz.de/service/schaden-melden/'
          },
          headers: {
            'Content-Type': 'application/json',
            Authorization: 'Bearer ' + auth_token.value
          }
        }
      )) as DocumentCreateResponse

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

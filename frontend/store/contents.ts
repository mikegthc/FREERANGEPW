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
  const isLoading = ref(false)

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

        contentDocuments.value = docs.map((doc) => {
          const docId = doc.id.toString()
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

  // Handle content document creation - automatically start fake processing
  const handleContentDocumentCreated = async (
    document_id: string,
    with_brief: boolean = false
  ) => {
    console.log(
      `[DEBUG] Handling content document creation for ID: ${document_id}`
    )

    // Update document status if it exists in the list
    const docIndex = contentDocuments.value.findIndex(
      (doc) => doc.id.toString() === document_id
    )

    changeContentDocumentStatus(document_id, 'processing')
  }

  const changeContentDocumentStatus = async (
    document_id: string,
    status: string
  ) => {
    // Find the document in the store and update its status
    const docIndex = contentDocuments.value.findIndex(
      (d) => d.id.toString() === document_id
    )
    if (docIndex !== -1) {
      contentDocuments.value = contentDocuments.value.map((doc, index) =>
        index === docIndex ? { ...doc, status: status } : doc
      )
    }
  }

  const updateContentDocument = async (document_id: string, payload: any) => {
    const docIndex = contentDocuments.value.findIndex(
      (d) => d.id.toString() === document_id
    )
    if (docIndex !== -1) {
      contentDocuments.value = contentDocuments.value.map((doc, index) =>
        index === docIndex ? { ...doc, ...payload } : doc
      )
    }
  }

  return {
    contentDocuments,
    isLoading,
    paginationStatus,
    documentsFetched,
    documentFilterParameters,
    updateContentDocument,
    fetchContentDocuments,
    deleteContentDocument,
    handleContentDocumentCreated,
    changeContentDocumentStatus
  }
})

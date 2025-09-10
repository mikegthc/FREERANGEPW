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

  const fetchContentDocuments = async ({
    pageIndex = 0,
    pageSize = 15,
    filters = {}
  }: {
    pageIndex?: number
    pageSize?: number
    filters?: Record<string, any>
  } = {}) => {
    console.log(filters)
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
        contentDocuments.value = docs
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

  return {
    contentDocuments,
    isLoading,
    paginationStatus,
    documentsFetched,
    documentFilterParameters,
    fetchContentDocuments,
    deleteContentDocument
  }
})

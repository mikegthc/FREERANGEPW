import { defineStore } from 'pinia'
import { useToast } from '~/components/ui/toast'
import type {
  ContentBlock,
  ContentDocument,
  ContentMetadata
} from '~/types/content'
import { DocumentService } from '~/services/documentService'

export const useContentStore = defineStore('content', () => {
  const { toast } = useToast()

  const document = ref<ContentDocument | null>(null)
  const documentContent = ref<ContentBlock[] | null>(null)
  const overview = ref<DocumentOverview | null>()
  const performance = ref<DocumentPerformance | null>()
  const keywordsAnalysis = ref<DocumentKeywordAnalysis | null>()
  const competitorAnalysis = ref<DocumenCompetitorAnalysis | null>()
  const seoStructure = ref<DocumentSEOStructure | null>()
  const contentMetadata = ref<ContentMetadata | null>(null)

  const fetchDocument = async (documentId: number) => {
    try {
      const data = await DocumentService.fetchContentDocument(documentId)
      document.value = data

      const contentData = await DocumentService.fetchContentDocumentContent(
        documentId
      )

      documentContent.value = contentData

      overview.value = await DocumentService.fetchOverview(
        document.value.brief_id.toString()
      )

      performance.value = await DocumentService.fetchPerformance(
        document.value.brief_id.toString()
      )

      keywordsAnalysis.value = await DocumentService.fetchKeywords(
        document.value.brief_id.toString()
      )

      competitorAnalysis.value = await DocumentService.fetchCompetitors(
        document.value.brief_id.toString()
      )

      seoStructure.value = await DocumentService.fetchSeoStructure(
        document.value.brief_id.toString()
      )

      contentMetadata.value = await DocumentService.fetchContentMetadata(
        document.value.id
      )
    } catch (error) {
      console.error('[DocumentStore] Failed to fetch document:', error)
      throw error
    }
  }

  const updateDocument = async (payload: any) => {
    if (typeof document.value?.id != 'number') {
      return
    }

    document.value = await DocumentService.updateContentDocument(
      document.value?.id,
      payload
    )
  }

  const resetDocument = () => {
    document.value = null
    documentContent.value = null
    keywordsAnalysis.value = null
    competitorAnalysis.value = null
  }

  return {
    document,
    updateDocument,
    documentContent,
    overview,
    performance,
    keywordsAnalysis,
    competitorAnalysis,
    seoStructure,
    fetchDocument,
    resetDocument,
    contentMetadata
  }
})

import { defineStore } from 'pinia'
import { useToast } from '~/components/ui/toast'
import type { ContentBlock, ContentDocument } from '~/types/content'
import { DocumentService } from '~/services/documentService'

export const useContentStore = defineStore('content', () => {
  const { toast } = useToast()

  const document = ref<ContentDocument | null>(null)
  const documentContent = ref<ContentBlock[] | null>(null)
  const keywordsAnalysis = ref<DocumentKeywordAnalysis | null>()
  const competitorAnalysis = ref<DocumenCompetitorAnalysis | null>()

  const fetchDocument = async (documentId: number) => {
    try {
      const data = await DocumentService.fetchContentDocument(documentId)
      document.value = data

      const contentData = await DocumentService.fetchContentDocumentContent(
        documentId
      )

      documentContent.value = contentData

      keywordsAnalysis.value = await DocumentService.fetchKeywords(
        document.value.brief_id.toString()
      )

      competitorAnalysis.value = await DocumentService.fetchCompetitors(
        document.value.brief_id.toString()
      )
    } catch (error) {
      console.error('[DocumentStore] Failed to fetch document:', error)
      throw error
    }
  }

  const resetDocument = () => {
    document.value = null
    documentContent.value = null
    keywordsAnalysis.value = null
    competitorAnalysis.value = null
  }

  return {
    document,
    documentContent,
    keywordsAnalysis,
    competitorAnalysis,
    fetchDocument,
    resetDocument
  }
})

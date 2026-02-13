import { defineStore } from 'pinia'
import type {
  ContentBlock,
  ContentDocument,
  ContentMetadata
} from '~/types/content'
import { DocumentService } from '~/services/documentService'
import type { DocumentMetadata } from '~/types/metadata'

export const useContentStore = defineStore('content', () => {
  const document = ref<ContentDocument | null>(null)
  const documentContent = ref<ContentBlock[] | null>(null)
  const documentMetadata = ref<DocumentMetadata | null>(null)
  const overview = ref<DocumentOverview | null>()
  const performance = ref<DocumentPerformance | null>()
  const keywordsAnalysis = ref<DocumentKeywordAnalysis | null>()
  const competitorAnalysis = ref<DocumenCompetitorAnalysis | null>()
  const seoStructure = ref<DocumentSEOStructure | null>()
  const contentMetadata = ref<ContentMetadata | null>(null)
  const aiOutline = ref<AiOutline | null>(null)
  const initialLoading = ref(true)
  const contentMetadataLoading = ref(true)

  // Editor state - holds the current editor content as ContentBlock array
  const editorState = ref<ContentBlock[]>([])

  const fetchDocument = async (documentId: number) => {
    try {
      contentMetadataLoading.value = true

      const data = await DocumentService.fetchContentDocument(documentId)
      document.value = data

      overview.value = await DocumentService.fetchOverview(
        document.value.brief_id.toString()
      )

      const contentData = await DocumentService.fetchContentDocumentContent(
        documentId
      )
      documentContent.value = contentData

      contentMetadata.value = await DocumentService.fetchContentMetadata(
        document.value.id
      )

      contentMetadataLoading.value = false

      // ADD A WAIT FOR 10 SECONDS

      await nextTick()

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

      documentMetadata.value = await DocumentService.fetchMetadata(
        document.value.brief_id.toString()
      )

      aiOutline.value = await DocumentService.fetchAIHeadlines(
        document.value.id.toString()
      )

      // Set dynamic meta tags after data is loaded
      if (documentMetadata.value && seoStructure.value) {
        useDocumentMeta(document.value.id, 'content_optimization', document.value)
      }
    } catch (error) {
      console.error('[DocumentStore] Failed to fetch document:', error)
      throw error
    } finally {
      initialLoading.value = false
    }
  }

  const updateDocument = async (payload: any) => {
    if (!document.value?.id) {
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
    documentMetadata.value = null
    overview.value = null
    performance.value = null
    keywordsAnalysis.value = null
    competitorAnalysis.value = null
    seoStructure.value = null
    contentMetadata.value = null
    aiOutline.value = null
  }

  const refreshKeywordData = async () => {
    try {
      // Mark as loading by clearing current analysis
      keywordsAnalysis.value = null
      keywordsAnalysis.value = await DocumentService.fetchKeywords(
        document.value?.brief_id.toString() || ''
      )
    } catch (error) {
      console.error('[DocumentStore] Failed to refresh keyword data:', error)
      throw error
    }
  }

  // Update editor state
  const updateEditorState = (blocks: ContentBlock[]) => {
    editorState.value = blocks
  }

  // Reset editor state
  const resetEditorState = () => {
    editorState.value = []
  }

  const generateAIOutline = async () => {
    if (!document.value?.id) {
      return
    }

    aiOutline.value = null

    aiOutline.value = await DocumentService.generateAIHeadlines(
      document.value.id.toString()
    )
  }

  return {
    document,
    updateDocument,
    documentContent,
    documentMetadata,
    initialLoading,
    contentMetadataLoading,
    overview,
    performance,
    keywordsAnalysis,
    competitorAnalysis,
    seoStructure,
    aiOutline,
    generateAIOutline,
    fetchDocument,
    resetDocument,
    contentMetadata,
    refreshKeywordData,
    editorState,
    updateEditorState,
    resetEditorState
  }
})

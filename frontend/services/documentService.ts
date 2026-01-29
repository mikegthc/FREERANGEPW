// ~/services/documentService.ts

import type {
  ContentBlock,
  ContentDocument,
  ContentDocumentList,
  ContentMetadata,
  SharedDocument
} from '~/types/content'
import type { Document, DocumentList } from '~/types/document'
import type { DocumentMetadata } from '~/types/metadata'
import type { StreamingEvents } from '~/utils/streaming'

// ------------------------------------------------------------------------
// 📄 DOCUMENT
// ------------------------------------------------------------------------

const fetchDocuments = (query: any) =>
  $fetch<DocumentList>(`/api/documents`, { query })

const fetchDocument = (id: string) => $fetch<Document>(`/api/documents/${id}`)

const updateDocument = (id: string, payload: any) =>
  $fetch<Document>(`/api/documents/${id}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: payload
  })

const processDocument = (id: string) =>
  $fetch<Document>(`/api/documents/${id}/process`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' }
  })

const getDocumentProcessingStatus = (id: string) =>
  $fetch<DocumentProcessingStatus>(`/api/documents/${id}/processing-status`)

const fetchOverview = (id: string) =>
  $fetch<DocumentOverview>(`/api/documents/${id}/overview`)

const fetchPerformance = (id: string) =>
  $fetch<DocumentPerformance>(`/api/documents/${id}/performance`)

const fetchKeywords = (id: string) =>
  $fetch<DocumentKeywordAnalysis>(`/api/documents/${id}/keyword_analysis`)

const fetchCompetitors = (id: string) =>
  $fetch<DocumenCompetitorAnalysis>(`/api/documents/${id}/competitor_analysis`)

const fetchSeoStructure = (id: string) =>
  $fetch<DocumentSEOStructure>(`/api/documents/${id}/seo_structure`)

const fetchMetadata = (id: string) =>
  $fetch<DocumentMetadata>(`/api/documents/${id}/metadata`)

const fetchKeywordAnalysisPreview = (id: string, scoreConstants: string[]) =>
  $fetch<DocumentMetadata>(`/api/documents/${id}/keyword_analysis/preview`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: {
      weights: scoreConstants
    }
  })

const updateScoring = (id: string, scoreConstants: number[]) =>
  $fetch<DocumentMetadata>(`/api/documents/${id}/metadata`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: {
      keyword_scoring_weights: scoreConstants
    }
  })

const recalculatePlacements = (id: string) =>
  $fetch<TaskResponse>(`/api/documents/${id}/recalculate_placements`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' }
  })

const addKeywords = (id: string, keywords: string[]) =>
  $fetch<TaskResponse>(`/api/documents/${id}/add_keywords`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: { keywords: keywords }
  })

const getKeywordsByIDs = (id: string, keywords: string[]) =>
  $fetch<KeywordData[]>(`/api/documents/${id}/get_keywords_by_ids`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: { keyword_ids: keywords }
  })
// ------------------------------------------------------------------------
// 📄 CONTENT DOCUMENT
// ------------------------------------------------------------------------

const fetchContentDocuments = (query: any) =>
  $fetch<ContentDocumentList>(`/api/content-optimizations`, {
    query
  })

const addContentDocument = (payload: any) =>
  $fetch<ContentDocument>(`/api/content-optimizations`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: payload
  })

const updateContentDocument = (id: number, payload: any) =>
  $fetch<ContentDocument>(`/api/content-optimizations/${id}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: payload
  })

const fetchContentDocument = (id: number) =>
  $fetch<ContentDocument>(`/api/content-optimizations/${id}`)

const deleteContentDocument = (id: number) =>
  $fetch<ContentDocument>(`/api/content-optimizations/${id}`, {
    method: 'DELETE',
    headers: { 'Content-Type': 'application/json' }
  })

const fetchContentDocumentContent = (id: number) =>
  $fetch<ContentBlock[]>(`/api/content-optimizations/${id}/page_contents`, {
    query: {
      limit: 1000,
      skip: 0
    }
  })

const createContentDocumentContent = (id: number, payload: any) =>
  $fetch<ContentBlock>(`/api/content-optimizations/${id}/page_contents`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: payload
  })

const createMultiContentBlocks = (
  id: number,
  payload: {
    prev_position?: string | null
    next_position?: string | null
    page_contents: Array<{
      type: string
      content?: string
      level?: number
    }>
  }
) =>
  $fetch<ContentBlock[]>(
    `/api/content-optimizations/${id}/page_contents/create-multi`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: payload
    }
  )

const deleteMultiContentBlocks = (id: number, blockIDArray: number[]) =>
  $fetch<ContentBlock>(
    `/api/content-optimizations/${id}/page_contents/delete-multi`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: { page_content_ids: blockIDArray }
    }
  )

const restoreMultiContentBlocks = (id: number, blockIDArray: number[]) =>
  $fetch<ContentBlock>(
    `/api/content-optimizations/${id}/page_contents/restore-multi`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: { page_content_ids: blockIDArray }
    }
  )

const updateContentDocumentContent = (
  document_id: number,
  block_id: number,
  payload: any
) =>
  $fetch(
    `/api/content-optimizations/${document_id}/page_contents/${block_id}`,
    {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: payload
    }
  )

const rewriteContentDocumentContent = (
  id: number,
  block_id: number,
  payload: any,
  events?: StreamingEvents
) => {
  return streamSSE(
    `/api/content-optimizations/${id}/page_contents/${block_id}/rewrite`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    },
    events
  )
}

const rewriteMultiContentDocumentContent = (
  id: number,
  payload: any,
  events?: StreamingEvents
) => {
  return streamSSE(
    `/api/content-optimizations/${id}/page_contents/rewrite-multi`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    },
    events
  )
}

const replaceMultiContentDocumentContent = (
  id: number,
  payload: {
    page_content_ids: number[]
    replacements: Array<{
      type: string
      content: string
      level?: number | null
    }>
  }
) => {
  return $fetch<ContentBlock[]>(
    `/api/content-optimizations/${id}/page_contents/replace-multi`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: payload
    }
  )
}

const generateContentDocumentContent = (
  id: number,
  block_id: number,
  payload: any,
  events?: StreamingEvents
) => {
  return streamSSE(
    `/api/content-optimizations/${id}/page_contents/${block_id}/generate`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    },
    events
  )
}

const fetchContentMetadata = (id: number) =>
  $fetch<ContentMetadata>(`/api/content-optimizations/${id}/metadata`)

const updateContentMetadata = (id: number, payload: any) =>
  $fetch<ContentMetadata>(`/api/content-optimizations/${id}/metadata`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: payload
  })

const rewriteContentMetadata = (
  id: number,
  payload: any,
  events?: StreamingEvents
) => {
  return streamSSE(
    `/api/content-optimizations/${id}/metadata/rewrite`,
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    },
    events
  )
}

const fetchAIHeadlines = (id: string) =>
  $fetch<AiOutline>(`/api/content-optimizations/${id}/ai_headlines`)

const generateAIHeadlines = (id: string) =>
  $fetch<AiOutline>(`/api/content-optimizations/${id}/generate_headlines`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' }
  })

const shareContentDocument = (id: number, payload: any) =>
  $fetch<SharedDocument>(`/api/content-optimizations/${id}/share`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: payload
  })

const fetchSharedToContentDocument = (id: number) =>
  $fetch<SharedDocument[]>(`/api/content-optimizations/${id}/shared_to`)

const processContentDocument = (id: number) =>
  $fetch<ContentDocument>(`/api/content-optimizations/${id}/process`)

const processingStatusContentDocument = (id: number) =>
  $fetch<ContentDocument>(`/api/content-optimizations/${id}/processing-status`)

// ------------------------------------------------------------------------
// 📄 TASKS
// ------------------------------------------------------------------------

const taskInfo = (jobID: string) =>
  $fetch<TaskResponse>(`/api/tasks/info/${jobID}`)

// ------------------------------------------------------------------------
// EXPORT
// ------------------------------------------------------------------------

export const DocumentService = {
  // Document
  fetchDocuments,
  fetchDocument,
  processDocument,
  getDocumentProcessingStatus,
  updateDocument,
  fetchOverview,
  fetchPerformance,
  fetchKeywords,
  fetchCompetitors,
  fetchSeoStructure,
  fetchMetadata,
  fetchKeywordAnalysisPreview,
  updateScoring,
  recalculatePlacements,

  // Keywords
  addKeywords,
  getKeywordsByIDs,

  //Content Documents
  fetchContentDocuments,
  addContentDocument,
  updateContentDocument,
  fetchContentDocument,
  deleteContentDocument,
  fetchContentDocumentContent,
  createContentDocumentContent,
  createMultiContentBlocks,
  updateContentDocumentContent,
  deleteMultiContentBlocks,
  restoreMultiContentBlocks,
  rewriteContentDocumentContent,
  rewriteMultiContentDocumentContent,
  replaceMultiContentDocumentContent,
  generateContentDocumentContent,
  fetchContentMetadata,
  updateContentMetadata,
  rewriteContentMetadata,
  fetchAIHeadlines,
  generateAIHeadlines,
  shareContentDocument,
  fetchSharedToContentDocument,
  processContentDocument,
  processingStatusContentDocument,

  // Tasks
  taskInfo
}

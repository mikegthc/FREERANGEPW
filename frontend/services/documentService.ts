// ~/services/documentService.ts

import type {
  ContentBlock,
  ContentDocument,
  ContentDocumentList,
  ContentMetadata
} from '~/types/content'
import type { Document, DocumentList } from '~/types/document'
import type { DocumentMetadata } from '~/types/metadata'

type StreamingEvents = {
  onDelta?: (chunk: string) => void
  onFinal?: (result: object) => void
  onNoOp?: (result: object) => void
  onResponseID?: (text: string) => void
  onDone?: () => void
  onError?: (err: Error) => void
}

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

// ------------------------------------------------------------------------
// EXPORT
// ------------------------------------------------------------------------

export const DocumentService = {
  // Document
  fetchDocuments,
  fetchDocument,
  updateDocument,
  fetchOverview,
  fetchPerformance,
  fetchKeywords,
  fetchCompetitors,
  fetchSeoStructure,
  fetchMetadata,
  // Keywords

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
  generateAIHeadlines
}

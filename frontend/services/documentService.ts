// ~/services/documentService.ts

import type {
  ContentBlock,
  ContentDocument,
  ContentDocumentList
} from '~/types/content'
import type { Document, DocumentList } from '~/types/document'
import type { DocumentMetadata } from '~/types/metadata'

// ------------------------------------------------------------------------
// 📄 DOCUMENT
// ------------------------------------------------------------------------

const fetchDocuments = (query: any) =>
  $fetch<DocumentList>(`/api/documents`, { query })

const fetchDocument = (id: string) => $fetch<Document>(`/api/documents/${id}`)

const fetchKeywords = (id: string) =>
  $fetch<DocumentKeywordAnalysis>(`/api/documents/${id}/keyword_analysis`)

const fetchMetadata = (id: string) =>
  $fetch<DocumentMetadata>(`/api/documents/${id}/metadata`)

// ------------------------------------------------------------------------
// 📄 CONTENT DOCUMENT
// ------------------------------------------------------------------------

const fetchContentDocuments = (query: any) =>
  $fetch<ContentDocumentList>(`/api/content-optimizations`, {
    query
  })

const addContentDocuments = (payload: any) =>
  $fetch<ContentDocument>(`/api/content-optimizations`, {
    method: 'POST',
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
  $fetch<ContentBlock[]>(`/api/content-optimizations/${id}/page_contents`)

// ------------------------------------------------------------------------
// EXPORT
// ------------------------------------------------------------------------

export const DocumentService = {
  // Document
  fetchDocuments,
  fetchDocument,
  fetchKeywords,
  fetchMetadata,

  // Keywords

  //Content Documents
  fetchContentDocuments,
  addContentDocuments,
  fetchContentDocument,
  deleteContentDocument,
  fetchContentDocumentContent
}

// ~/services/documentService.ts

import type { Document, DocumentList } from '~/types/document'
import type { DocumentMetadata } from '~/types/metadata'

// ------------------------------------------------------------------------
// 📄 DOCUMENT
// ------------------------------------------------------------------------

const fetchDocuments = (query: any) =>
  $fetch<DocumentList>(`/api/documents`, query)

const fetchDocument = (id: string) => $fetch<Document>(`/api/documents/${id}`)

const fetchKeywords = (id: string) =>
  $fetch<DocumentKeywordAnalysis>(`/api/documents/${id}/keyword_analysis`)

const fetchMetadata = (id: string) =>
  $fetch<DocumentMetadata>(`/api/documents/${id}/metadata`)

// ------------------------------------------------------------------------
// EXPORT
// ------------------------------------------------------------------------

export const DocumentService = {
  // Document
  fetchDocuments,
  fetchDocument,
  fetchKeywords,
  fetchMetadata
}

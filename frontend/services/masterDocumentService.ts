// ------------------------------------------------------------------------
// 📄 PROJECT
// ------------------------------------------------------------------------

import type {
  MasterDocument,
  MasterDocumentList
} from '~/types/master_document'

const fetchMasterDocuments = (query: any) =>
  $fetch<MasterDocumentList>(`/api/master-documents`, { query })

const fetchMasterDocument = (id: string) =>
  $fetch<MasterDocument>(`/api/master-documents/${id}`)

const updateMasterDocument = (id: number, masterDocument: { title: string }) =>
  $fetch<MasterDocument>(`/api/master-documents/${id}`, {
    method: 'PUT',
    body: masterDocument
  })

const deleteMasterDocument = (id: number) =>
  $fetch(`/api/master-documents/${id}`, {
    method: 'DELETE'
  })

export const MasterDocumentService = {
  fetchMasterDocuments,
  fetchMasterDocument,
  updateMasterDocument,
  deleteMasterDocument
}

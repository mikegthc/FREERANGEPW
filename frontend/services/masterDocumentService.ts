// ------------------------------------------------------------------------
// 📄 PROJECT
// ------------------------------------------------------------------------

const fetchMasterDocuments = (query: any) =>
  $fetch(`/api/master-documents`, { query })

const fetchMasterDocument = (id: string) =>
  $fetch(`/api/master-documents/${id}`)

const updateMasterDocument = (id: number, masterDocument: { title: string }) =>
  $fetch(`/api/master-documents/${id}`, {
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

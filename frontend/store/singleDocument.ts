// ~/stores/singleDocument.ts

import { defineStore } from 'pinia'
import { DocumentService } from '~/services/documentService'
import type { DocumentItem } from './document'

export const useSingleDocumentStore = defineStore('singleDocument', () => {
  // ------------------------------------------------------------------------
  // 📄 DOCUMENT
  // ------------------------------------------------------------------------

  // 👉 State
  const document = ref<DocumentItem | null>(null)

  // 👉 Actions
  const setDocument = async (documentItem: DocumentItem) => {
    document.value = documentItem
  }

  const updateDocument = async (payload) => {
    if (typeof document.value?.id != 'string') {
      return
    }

    document.value = await DocumentService.updateDocument(
      document.value?.id,
      payload
    )
  }

  // ------------------------------------------------------------------------
  // EXPORT STORE
  // ------------------------------------------------------------------------

  return {
    // Document
    document,
    setDocument,
    updateDocument
  }
})

<template>
  <div class="w-full px-4 py-10 max-w-7xl mx-auto">
    <div class="flex justify-between mb-6">
      <h1 class="text-2xl font-semibold">Documents</h1>
      <Button
        @click="showCreateDialog = true"
        v-if="!isLoading">
        Create Document
      </Button>
    </div>

    <DocumentsIndexDataTable v-if="!isLoading && documentsFetched" />
    <DocumentsIndexDataTableSkeleton v-else />

    <Dialog :open="showCreateDialog" @update:open="showCreateDialog = $event">
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Create Document</DialogTitle>
          <DialogDescription>
            Fill out the form below to create a new document.
          </DialogDescription>
        </DialogHeader>
        <DocumentsCreateForm @document-created="onDocumentCreated" />
      </DialogContent>
    </Dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, defineComponent, computed, nextTick, watch } from 'vue'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription
} from '~/components/ui/dialog'
import { Button } from '~/components/ui/button'
import { useDocumentStore } from '~/store/document'
import DocumentsCreateForm from '~/components/Document/CreateForm.vue'
import DocumentsIndexDataTable from '~/components/Document/IndexDataTable.vue'
import DocumentsIndexDataTableSkeleton from '~/components/Document/IndexDataTableSkeleton.vue'
import { useToast } from '~/components/ui/toast'

const { toast } = useToast()
const documentStore = useDocumentStore()
const showCreateDialog = ref(false)

// Use computed properties to access the store state
const isLoading = computed(() => documentStore.isLoading)
const documentsFetched = computed(() => documentStore.documentsFetched)

// Handle document creation
const onDocumentCreated = (documentId: string) => {
  showCreateDialog.value = false
  // Refresh the documents list
  documentStore.fetchDocuments()
}
</script>

<style>
/* No styles needed */
</style> 
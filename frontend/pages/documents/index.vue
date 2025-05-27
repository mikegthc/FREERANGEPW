<template>
  <div class="w-full px-4 py-10 max-w-7xl mx-auto">
    <div class="flex justify-between mb-6"></div>

    <DocumentsIndexDataTable v-if="!isLoading && documentsFetched" />
    <DocumentsIndexDataTableSkeleton v-else />

    <Dialog
      :open="showCreateDialog"
      @update:open="showCreateDialog = $event">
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
import { useRouter } from 'vue-router'

const router = useRouter()
router.replace('/')
</script>

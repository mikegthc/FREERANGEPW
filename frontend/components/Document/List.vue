<template>
  <DocumentIndexDataTable v-if="store.documentsFetched" />
  <DocumentIndexDataTableSkeleton v-else />
</template>

<script lang="ts" setup>
import { useDocumentStore } from '~/store/document'

const store = useDocumentStore()

onMounted(() => {
  store.fetchDocuments()
})
</script>

<style></style>

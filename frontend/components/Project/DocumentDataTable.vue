<template>
  <div>
    <span
      v-for="document in documents"
      :key="document.id">
      {{ document.title }}
    </span>
  </div>
</template>

<script setup lang="ts">
import { DocumentService } from '~/services/documentService'
import type { Document } from '~/types/document'

const props = defineProps<{
  projectId: number
}>()

const documents = ref<Document[]>([])

onMounted(async () => {
  try {
    const response = await DocumentService.fetchDocuments({
      project_id: props.projectId
    })
    documents.value = response.items
  } catch (error) {
    console.error(error)
  }
})
</script>

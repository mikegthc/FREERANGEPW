<template>
  <div class="flex justify-center">
    <div
      class="ml-0 lg:ml-72 xl:ml-36 2xl:ml-0 max-w-[932px] min-w-[932px] px-4 py-8 flex-1 flex flex-col gap-12 print:ml-0 print:max-w-[816px] print:min-w-[816px]">
      <ClientOnly>
        <LazyLibraryTiptapEditor
          :content="contentData"
          v-if="contentData" />
      </ClientOnly>
    </div>
  </div>
</template>
<script lang="ts" setup>
import { useToast } from '~/components/ui/toast'
import { useDocumentStore } from '~/store/document'
import type { ContentBlock } from '~/types/content'

const route = useRoute()
const contentDocumentID = <string>route.params.id

const { toast } = useToast()

const {
  getDocument,
  getContentDocument,
  getContentDocumentPageContents,
  getDocumentKeywordAnalysis
} = useDocumentStore()

const documentContent = ref(null)
const contentData = ref<ContentBlock[] | null>(null)

onMounted(async () => {
  try {
    documentContent.value = await getContentDocument(contentDocumentID)
    if (!documentContent.value) {
      console.error('[DEBUG] Failed to load document data')
      return
    }

    const response = await getContentDocumentPageContents(contentDocumentID)
    console.log('[DEBUG] Page Contents Response:', response)
    contentData.value = response
  } catch (error) {
    console.error('[DEBUG] Error loading document:', error)
  }
})
</script>

<template>
  <div class="flex flex-col items-start flex-1 self-stretch h-screen">
    <AppHeader>
      <template v-slot:header_left>
        <div class="flex items-center gap-2 max-w-[300px]">
          <NuxtLink
            to="/"
            class="flex w-9 h-9 justify-center items-center rounded-md border border-zinc-200 shadow-sm">
            <LucideArrowLeft class="w-4 h-4" />
          </NuxtLink>
          <NuxtLink
            to="/?page=content_optimizer"
            class="text-xs hover:underline">
            Documents
          </NuxtLink>
          <span class="text-xs">/</span>
          <h1 class="text-xs font-semibold truncate">
            {{
              (documentContent as any)?.title ||
              `${documentContent?.focus_keyword || 'Document'} (${
                documentContent?.language || ''
              })`
            }}
          </h1>
        </div>
      </template>
      <template
        name="header_center"
        v-if="documentContent"
        v-slot:header_center>
        <div class="flex justify-center w-full min-w-[300px]">
          <Tabs
            default-value="account"
            v-model="mode">
            <TabsList class="grid w-full grid-cols-2">
              <TabsTrigger
                class="w-32"
                value="edit">
                Edit
              </TabsTrigger>
              <TabsTrigger
                class="w-32"
                value="preview">
                Preview
              </TabsTrigger>
            </TabsList>
          </Tabs>
        </div>
      </template>
      <template
        v-slot:header_right
        name="header_right"
        v-if="documentContent">
        <div class="flex">
          <Button
            variant="outline"
            size="sm"
            :disabled="step < 5"
            @click="exportToPDF">
            Export
          </Button>
        </div>
      </template>
    </AppHeader>
    <div class="flex self-stretch items-start mt-14">
      <div class="flex flex-col flex-1 px-px border-r border-zinc-200 bg-white">
        <div class="flex justify-center">
          <div
            class="ml-auto xl:ml-36 2xl:ml-0 max-w-[932px] px-4 py-8 flex-1 flex flex-col gap-12 print:ml-0 print:max-w-[816px] print:min-w-[816px]">
            <ClientOnly>
              <LazyLibraryTiptapEditor
                :content="contentData"
                v-if="contentData" />
            </ClientOnly>
          </div>
        </div>
      </div>

      <!-- Side -->
      <ContentSideMenu />
    </div>
  </div>
</template>

<script lang="ts" setup>
import { LucideArrowLeft } from 'lucide-vue-next'
import { useToast } from '~/components/ui/toast'
import { useDocumentStore } from '~/store/document'
import type { ContentBlock } from '~/types/content'

const route = useRoute()
const contentDocumentID = <string>route.params.id

const { toast } = useToast()

const mode = ref('')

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
    contentData.value = response
  } catch (error) {
    console.error('[DEBUG] Error loading document:', error)
  }
})
</script>

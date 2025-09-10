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
              contentStore.document?.title ||
              `${contentStore.document?.focus_keyword || 'Document'} (${
                contentStore.document?.language || ''
              })`
            }}
          </h1>
        </div>
      </template>
      <template
        name="header_center"
        v-if="contentStore.document"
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
        v-if="contentStore.document">
        <div class="flex">
          <Button
            variant="outline"
            size="sm">
            Export
          </Button>
        </div>
      </template>
    </AppHeader>
    <div
      class="flex self-stretch items-start justify-end mt-14 bg-white h-[calc(100vh-3.5rem)]">
      <ClientOnly>
        <LazyLibraryTiptapEditor
          :content="contentStore.documentContent"
          v-if="contentStore.documentContent" />
      </ClientOnly>

      <!-- Side -->
      <ContentSideMenu />
    </div>
  </div>
</template>

<script lang="ts" setup>
import { LucideArrowLeft } from 'lucide-vue-next'
import { useToast } from '~/components/ui/toast'
import { useContentStore } from '~/store/content'
import { useDocumentStore } from '~/store/document'
import type { ContentBlock } from '~/types/content'

const route = useRoute()
const contentDocumentID = parseInt(<string>route.params.id)

const { toast } = useToast()

const mode = ref('')

const contentStore = useContentStore()

onMounted(async () => {
  try {
    contentStore.fetchDocument(contentDocumentID)
  } catch (error) {
    console.error('[DEBUG] Error loading document:', error)
  }
})
</script>

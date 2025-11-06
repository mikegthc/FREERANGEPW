<template>
  <div class="flex flex-col items-start flex-1 self-stretch h-screen">
    <AppHeader>
      <template v-slot:header_left>
        <div class="flex items-center gap-2 max-w-[300px]">
          <NuxtLink
            to="/?page=content_optimizer"
            class="flex w-9 h-9 justify-center items-center rounded-md border color-border shadow-sm">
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
            v-model="mode"
            @update:model-value="">
            <TabsList class="grid w-full grid-cols-2">
              <TabsTrigger
                class="w-32"
                value="brief">
                Brief
              </TabsTrigger>
              <TabsTrigger
                class="w-32 active"
                value="editor">
                Editor
              </TabsTrigger>
            </TabsList>
          </Tabs>
        </div>
      </template>
      <template
        v-slot:header_right
        name="header_right"
        v-if="contentStore.document">
        <div class="flex gap-2">
          <AppHeaderStatusSwitch :variant="'content'" />
          <DropdownMenu>
            <DropdownMenuTrigger as-child>
              <Button
                variant="outline"
                size="sm"
                class="w-9 h-9 justify-center items-center"
                :disabled="exportingPdf">
                <LucideEllipsis
                  class="w-4 h-4"
                  v-if="!exportingPdf" />
                <LucideLoaderCircle
                  class="w-4 h-4 animate-spin"
                  v-else />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent
              class="w-48"
              align="end">
              <DropdownMenuItem @click="exportEditorToPDF">
                <span v-if="!exportingPdf">Export as PDF</span>
                <span v-else>Exporting PDF…</span>
              </DropdownMenuItem>
              <DropdownMenuItem @click="exportEditorToWord">
                Export as Word (.doc)
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </template>
    </AppHeader>
    <div
      class="flex self-stretch items-start justify-end mt-14 color-bg h-[calc(100vh-3.5rem)]"
      v-if="mode === 'editor'">
      <ClientOnly>
        <LazyLibraryTiptapEditor
          ref="tiptapRef"
          :content="contentStore.documentContent"
          :metadata="contentStore.contentMetadata"
          v-if="contentStore.documentContent && contentStore.contentMetadata" />
      </ClientOnly>

      <!-- Side -->
      <ContentSideMenu />
    </div>
    <div
      v-else
      class="mt-24 mx-auto">
      <DocumentPreview />
    </div>
  </div>
</template>

<script lang="ts" setup>
import {
  LucideArrowLeft,
  LucideEllipsis,
  LucideLoader,
  LucideLoaderCircle
} from 'lucide-vue-next'
import { useToast } from '~/components/ui/toast'
import { useContentStore } from '~/store/content'
import {
  DropdownMenu,
  DropdownMenuTrigger,
  DropdownMenuContent,
  DropdownMenuItem
} from '~/components/ui/dropdown-menu'
import { convertJsonToTiptap } from '~/utils/jsonToTiptap'

function cleanHtmlForWord(inputHtml: string): string {
  if (!inputHtml) return inputHtml
  let html = inputHtml
  // Unwrap custom block wrapper divs to avoid extra spacing wrappers
  html = html.replace(
    /<div[^>]*class=["'][^"']*customBlock[^"']*["'][^>]*>([\s\S]*?)<\/div>/gi,
    '$1'
  )
  // Remove ProseMirror trailing breaks
  html = html.replace(/<br[^>]*ProseMirror-trailingBreak[^>]*>/gi, '')
  // Remove empty list items
  html = html.replace(/<li>(?:\s|&nbsp;|<br\s*\/?\s*>)*<\/li>/gi, '')
  // Remove empty paragraphs like <p></p>, <p><br></p>, <p>&nbsp;</p>
  html = html.replace(/<p>(?:\s|&nbsp;|<br\s*\/?\s*>)*<\/p>/gi, '')
  // Remove empty headings
  html = html.replace(/<h[1-6]>(?:\s|&nbsp;|<br\s*\/?\s*>)*<\/h[1-6]>/gi, '')
  // Collapse whitespace between tags
  html = html.replace(/>\s+</g, '><')
  // Remove repeated empty paragraphs if any left
  html = html.replace(/(?:<p>\s*<\/p>\s*){2,}/gi, '')
  return html
}

function cleanHtmlForPDF(inputHtml: string): string {
  if (!inputHtml) return inputHtml
  let html = inputHtml
  // Remove image blocks: <figure data-type="imageBlock">...</figure>
  html = html.replace(
    /<figure[^>]*data-type=["']imageBlock["'][^>]*>[\s\S]*?<\/figure>/gi,
    ''
  )
  // Remove standalone <img> tags
  html = html.replace(/<img[^>]*>/gi, '')
  // Unwrap custom block wrapper divs to avoid extra spacing wrappers
  html = html.replace(
    /<div[^>]*class=["'][^"']*customBlock[^"']*["'][^>]*>([\s\S]*?)<\/div>/gi,
    '$1'
  )
  // Remove ProseMirror trailing breaks
  html = html.replace(/<br[^>]*ProseMirror-trailingBreak[^>]*>/gi, '')
  // Remove empty list items
  html = html.replace(/<li>(?:\s|&nbsp;|<br\s*\/?\s*>)*<\/li>/gi, '')
  // Remove empty paragraphs like <p></p>, <p><br></p>, <p>&nbsp;</p>
  html = html.replace(/<p>(?:\s|&nbsp;|<br\s*\/?\s*>)*<\/p>/gi, '')
  // Remove empty headings
  html = html.replace(/<h[1-6]>(?:\s|&nbsp;|<br\s*\/?\s*>)*<\/h[1-6]>/gi, '')
  // Collapse whitespace between tags
  html = html.replace(/>\s+</g, '><')
  // Remove repeated empty paragraphs if any left
  html = html.replace(/(?:<p>\s*<\/p>\s*){2,}/gi, '')
  return html
}

const route = useRoute()
const contentDocumentID = parseInt(<string>route.params.id)

const { toast } = useToast()

const mode = ref('editor')

const contentStore = useContentStore()

onMounted(async () => {
  try {
    contentStore.fetchDocument(contentDocumentID)
  } catch (error) {
    console.error('[DEBUG] Error loading document:', error)
  }
})

onUnmounted(() => {
  contentStore.resetDocument()
})

const tiptapRef = ref()
const exportingPdf = ref(false)

// Helper function to generate filename in format: {title_slug}-{docId}-{yyyy-mm-dd}.{ext}
const generateFilename = (
  title: string,
  docId: number,
  extension: string
): string => {
  // Convert title to slug (lowercase, replace spaces and special chars with hyphens)
  const titleSlug = (title || 'document')
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9\s-]/g, '') // Remove special characters
    .replace(/\s+/g, '-') // Replace spaces with hyphens
    .replace(/-+/g, '-') // Replace multiple hyphens with single hyphen
    .replace(/^-|-$/g, '') // Remove leading/trailing hyphens

  // Format date as yyyy-mm-dd
  const today = new Date()
  const year = today.getFullYear()
  const month = String(today.getMonth() + 1).padStart(2, '0')
  const day = String(today.getDate()).padStart(2, '0')
  const dateStr = `${year}-${month}-${day}`

  return `${titleSlug}-${docId}-${dateStr}.${extension}`
}

const exportEditorToPDF = async () => {
  try {
    exportingPdf.value = true
    let html = tiptapRef.value?.getEditorHTML?.() || ''
    if (!html || html.trim().length === 0) {
      const blocks = contentStore.documentContent
      if (blocks && Array.isArray(blocks)) {
        html = convertJsonToTiptap(blocks)
      }
    }
    html = cleanHtmlForPDF(html)
    const title =
      contentStore.document?.title ||
      `${contentStore.document?.focus_keyword || 'Document'} (${
        contentStore.document?.language || ''
      })`

    const filename = generateFilename(title, contentDocumentID, 'pdf')

    const styles = `body{font-family:Arial,Helvetica,sans-serif;font-size:14pt;line-height:1.35;color:#111;margin:20px;} h1,h2,h3,h4,h5,h6{margin:10px 0 6px;} p{margin:0 0 6px;} ul,ol{margin:0 0 6px 20px;padding:0;} li{margin:0 0 4px 0;} table{border-collapse:collapse;margin:6px 0;} table,th,td{border:1px solid #ccc;} th,td{padding:6px 8px;}`
    const fullHtml = `<!DOCTYPE html><html><head><meta charset="utf-8"><style>${styles}</style></head><body>${html}</body></html>`

    const res = await fetch('/api/export/pdf', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ html: fullHtml, filename })
    })

    if (!res.ok) throw new Error('PDF generation failed')

    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  } catch (e) {
    console.error('Export to PDF failed', e)
    toast({
      title: 'Export failed',
      description: 'Could not export PDF',
      variant: 'destructive'
    })
  } finally {
    exportingPdf.value = false
  }
}

const exportEditorToWord = () => {
  try {
    let html = tiptapRef.value?.getEditorHTML?.() || ''
    if (!html || html.trim().length === 0) {
      const blocks = contentStore.documentContent
      if (blocks && Array.isArray(blocks)) {
        html = convertJsonToTiptap(blocks)
      }
    }
    html = cleanHtmlForWord(html)
    const title =
      contentStore.document?.title ||
      `${contentStore.document?.focus_keyword || 'Document'} (${
        contentStore.document?.language || ''
      })`

    const filename = generateFilename(title, contentDocumentID, 'doc')

    // Minimal HTML Word-compatible document with tighter styles
    const styles = `body{font-family:Arial,Helvetica,sans-serif;font-size:12pt;line-height:1.35;color:#111;margin:20px;} h1,h2,h3,h4,h5,h6{margin:10px 0 6px;} p{margin:0 0 6px;} ul,ol{margin:0 0 6px 20px;padding:0;} li{margin:0 0 4px 0;} table{border-collapse:collapse;margin:6px 0;} table,th,td{border:1px solid #ccc;} th,td{padding:6px 8px;}`
    const fullHtml = `<!DOCTYPE html><html><head><meta charset="utf-8"><title>${
      title || 'document'
    }</title><style>${styles}</style></head><body>${html}</body></html>`

    const blob = new Blob([fullHtml], {
      type: 'application/msword;charset=utf-8'
    })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  } catch (e) {
    console.error('Export to Word failed', e)
    toast({
      title: 'Export failed',
      description: 'Could not export document',
      variant: 'destructive'
    })
  }
}
</script>

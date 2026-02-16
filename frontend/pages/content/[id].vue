<template>
  <div class="flex flex-col items-start flex-1 self-stretch h-screen">
    <AppHeader>
      <template v-slot:header_left>
        <div class="flex items-center gap-2 max-w-[300px]">
          <NuxtLink
            to="/?page=content_optimizer"
            class="flex w-9 h-9 justify-center items-center rounded-md shadow-sm hover:bg-accent"
            aria-label="Back to content optimizer">
            <LucideArrowLeft class="w-4 h-4" />
          </NuxtLink>
          <div class="flex flex-col gap-0.5 overflow-hidden">
            <div class="flex items-center gap-2 overflow-hidden">
              <span class="text-xs text-muted-foreground shrink-0">
                #CO-{{ contentStore.document?.id }}
              </span>
              <h1
                class="text-xs font-medium whitespace-nowrap overflow-hidden text-ellipsis">
                {{ contentStore.document?.title }}
              </h1>
              <div
                class="text-[10px] font-medium bg-accent px-1 rounded-full text-muted-foreground shrink-0 u">
                <TooltipProvider v-if="contentStore.document?.language">
                  <Tooltip>
                    <TooltipTrigger as-child>
                      <button
                        class="cursor-help"
                        aria-label="Language">
                        {{ contentStore.document?.language }}
                      </button>
                    </TooltipTrigger>
                    <TooltipContent>
                      <p>
                        {{ languages[contentStore.document?.language] }}
                      </p>
                    </TooltipContent>
                  </Tooltip>
                </TooltipProvider>
              </div>

              <div
                class="rounded-full overflow-hidden shrink-0 opacity-50 w-3.5 h-3.5">
                <TooltipProvider v-if="contentStore.document?.country">
                  <Tooltip>
                    <TooltipTrigger as-child>
                      <button
                        class="cursor-help w-3.5 h-3.5"
                        aria-label="Country">
                        <span
                          style="width: 16px; height: 16px"
                          :class="`overflow-hidden h-4 rounded-full fi fis fi-${(
                            contentStore.document?.country || ''
                          ).toLowerCase()}`"
                          :aria-label="`fi fi-${(
                            contentStore.document?.country || ''
                          ).toUpperCase()}`"></span>
                      </button>
                    </TooltipTrigger>
                    <TooltipContent>
                      <p>
                        {{
                          countries[
                            contentStore.document?.country.toLowerCase()
                          ]
                        }}
                      </p>
                    </TooltipContent>
                  </Tooltip>
                </TooltipProvider>
              </div>
            </div>
            <a
              class="group flex items-center gap-1 text-[10px] text-muted-foreground whitespace-nowrap overflow-hidden hover:text-foreground transition-colors cursor-pointer"
              target="_blank"
              :href="contentStore.document?.tracked_page_url">
              <span class="overflow-hidden text-ellipsis">
                {{
                  removeHttpsFromUrl(
                    contentStore.document?.tracked_page_url || ''
                  )
                }}
              </span>
              <LucideExternalLink
                class="w-2.5 h-2.5 shrink-0 opacity-0 group-hover:opacity-100 transition-opacity" />
            </a>
          </div>
        </div>
      </template>
      <template
        name="header_center"
        v-if="contentStore.document"
        v-slot:header_center>
        <div
          class="flex justify-center w-full min-w-[300px]"
          v-if="contentStore.document?.brief_display">
          <Tabs
            default-value="account"
            v-model="mode"
            @update:model-value="">
            <TabsList class="grid w-full grid-cols-2">
              <TabsTrigger
                class="px-2 h-7 w-[68px] rounded text-xs text-primary transition-colors"
                value="brief">
                Brief
              </TabsTrigger>
              <TabsTrigger
                class="px-2 h-7 w-[68px] rounded text-xs text-primary transition-colors"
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
                aria-label="Toggle Export Menu"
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
              <DropdownMenuGroup>
                <DropdownMenuItem
                  @click="shareDialogOpen = true"
                  class="gap-2">
                  <LucideShare2 class="w-4 h-4" />
                  Share
                </DropdownMenuItem>
              </DropdownMenuGroup>
              <DropdownMenuSeparator />
              <DropdownMenuGroup>
                <DropdownMenuItem
                  @click="exportEditorToPDF"
                  class="gap-2">
                  <LucideFileDown class="w-4 h-4" />
                  <span v-if="!exportingPdf">Export as PDF</span>
                  <span v-else>Exporting PDF…</span>
                </DropdownMenuItem>
                <DropdownMenuItem
                  @click="exportEditorToWord"
                  class="gap-2">
                  <LucideFileDown class="w-4 h-4" />
                  Export as Word (.doc)
                </DropdownMenuItem>
              </DropdownMenuGroup>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
        <Dialog v-model:open="shareDialogOpen">
          <DialogContent>
            <DialogHeader>
              <DialogTitle>
                Share "{{ contentStore.document?.title }}"
              </DialogTitle>
              <DialogDescription>
                Share this document with others via link or email invitation.
              </DialogDescription>
            </DialogHeader>
            <DocumentContentShareDialog />
          </DialogContent>
        </Dialog>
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
          v-if="!contentStore.contentMetadataLoading" />
        <div
          v-else
          class="flex flex-col items-center justify-center w-full h-full text-muted-foreground gap-2 text-sm">
          <LucideLoaderCircle class="w-6 h-6 animate-spin" />
          Loading...
        </div>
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
  LucideShare2,
  LucideExternalLink,
  LucideLoader,
  LucideLoaderCircle,
  LucideFileDown
} from 'lucide-vue-next'
import { useToast } from '~/components/ui/toast'
import { useContentStore } from '~/store/content'
import { removeHttpsFromUrl } from '~/utils'
import { convertJsonToTiptap } from '~/utils/jsonToTiptap'
import { countries, languages } from '~/constants/general'

const escapeHtml = (value: string): string =>
  value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')

const formatMetadataValue = (
  value: string | number | null | undefined
): string => {
  if (value === null || value === undefined) return 'N/A'
  const stringValue = String(value).trim()
  if (!stringValue.length) return 'N/A'
  return escapeHtml(stringValue)
}

const formatMetadataLink = (value: string | null | undefined): string => {
  if (!value) return 'N/A'
  const trimmed = value.trim()
  if (!trimmed.length) return 'N/A'
  const escaped = escapeHtml(trimmed)
  return `<a href="${escaped}" style="color:#0563C1;text-decoration:underline;">${escaped}</a>`
}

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

useDocumentMeta(contentDocumentID, 'content_optimization')

const { toast } = useToast()

const mode = ref('editor')

const contentStore = useContentStore()

const shareDialogOpen = ref(false)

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

    const styles = `
      body {
        font-family: Arial, Helvetica, sans-serif;
        font-size: 12pt;
        line-height: 1.5;
        color: #111;
        margin: 20px;
      }
      * {
        line-height: 18pt;
      }
      h1,
      h2,
      h3,
      h4,
      h5,
      h6 {
        margin: 10px 0 6px;
        line-height: 1.5;
      }
      h1 {
        margin: 18px 0 8px;
        font-size: 28pt;
        line-height: 42pt;
        font-weight: bold;
      }
      h2 {
        margin: 16px 0 8px;
        font-size: 24pt;
        line-height: 36pt;
        font-weight: bold;
      }
      h3 {
        margin: 14px 0 8px;
        font-size: 20pt;
        line-height: 30pt;
        font-weight: bold;
      }
      h4 {
        margin: 12px 0 8px;
        font-size: 16pt;
        line-height: 24pt;
        font-weight: bold;
      }
      h5 {
        margin: 10px 0 6px;
        font-size: 12pt;
        line-height: 18pt;
        font-weight: bold;
      }
      h6 {
        margin: 8px 0 6px;
        font-size: 11pt;
        line-height: 16pt;
        font-weight: bold;
      }
      p {
        margin: 0 0 6px;
        line-height: 18pt;
      }
      ul,
      ol {
        margin: 0 0 6px 20px;
        padding: 0;
      }
      li {
        margin: 0 0 4px 0;
      }
      a {
        color: #0563C1;
        text-decoration: underline;
      }
      table {
        border-collapse: collapse;
        margin: 6px 0;
      }
      table,
      th,
      td {
        border: 1px solid #ccc;
      }
      th,
      td {
        padding: 6px 8px;
      }
    `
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
    const styles = `
    @page WordSection1 {
        size: A4;
        margin: 10mm 12mm 10mm 12mm;
      }

      div.WordSection1 {
        page: WordSection1;
      }

      @page {
        size: A4;
        margin: 10mm 12mm 10mm 12mm; /* top right bottom left */
        mso-page-border-surround-header: no;
        mso-page-border-surround-footer: no;
      }
      body {
        margin: 10mm 12mm 10mm 12mm; /* Word sometimes needs both */
      }
      body {
        font-family: Arial, Helvetica, sans-serif;
        font-size: 12pt;
        line-height: 1.5;
        color: #111;
      }
      *{
        line-height: 18pt;
      }
      h1,
      h2,
      h3,
      h4,
      h5,
      h6 {
        margin: 10px 0 6px;
        line-height: 1.5;
      }
      h1 {
        margin: 18px 0 8px;
        font-size: 28pt;
        line-height: 42pt;
        font-weight: bold;
      }
      h2 {
        margin: 16px 0 8px;
        font-size: 24pt;
        line-height: 36pt;
        font-weight: bold;
      }
      h3 {
        margin: 14px 0 8px;
        font-size: 20pt;
        line-height: 30pt;
        font-weight: bold;
      }
      h4 {
        margin: 12px 0 8px;
        font-size: 16pt;
        line-height: 24pt;
        font-weight: bold;
      }
      h5 {
        margin: 10px 0 6px;
        font-size: 12pt;
        line-height: 18pt;
        font-weight: bold;
      }
      h6 {
        margin: 8px 0 6px;
        font-size: 11pt;
        line-height: 16pt;
        font-weight: bold;
      }
      p {
        margin: 0 0 6px;
        line-height: 18pt;
      }
      ul,
      ol {
        margin: 0 0 6px 20px;
        padding: 0;
      }
      li {
        margin: 0 0 4px 0;
      }
      a {
        color: #0563c1;
        text-decoration: underline;
      }
      table {
        border-collapse: collapse;
        margin: 6px 0;
      }
      table,
      th,
      td {
        border: 1px solid #ccc;
      }
      th,
      td {
        padding: 6px 8px;
      }
      .doc-metadata {
        margin-bottom: 18px;
        padding: 12px;
        border: 1px solid #ccc;
        border-radius: 4px;
        background: #fafafa;
      }
      .doc-metadata h2 {
        margin: 0 0 10px;
        font-size: 14pt;
      }
      .doc-metadata p {
        margin: 0 0 8px;
        font-size: 12pt;
      }
      .doc-metadata strong {
        display: inline-block;
        min-width: 140px;
        font-weight: bold;
      }
      .doc-divider {
        display: block;
        width: 100%;
        margin: 16px 0 24px;
        height: 2px;
        background: #d1d1d1;
      }
    `

    const metadataRows = [
      {
        label: 'Meta title',
        value: formatMetadataValue(contentStore.contentMetadata?.title)
      },
      {
        label: 'Meta description',
        value: formatMetadataValue(contentStore.contentMetadata?.description)
      },
      {
        label: 'Language',
        value: formatMetadataValue(contentStore.document?.language)
      },
      {
        label: 'Brief ID',
        value: formatMetadataValue(contentStore.document?.brief_id)
      },
      {
        label: 'Document ID',
        value: formatMetadataValue(contentStore.document?.id)
      },
      {
        label: 'Link',
        value: formatMetadataLink(contentStore.document?.tracked_page_url)
      }
    ]
      .map(({ label, value }) => `<p><strong>${label}:</strong> ${value}</p>`)
      .join('')

    const metadataSection = `<section class="doc-metadata"><h2>Document metadata</h2>${metadataRows}</section><hr class="doc-divider" />`

    const fullHtml = `<!DOCTYPE html><html xmlns:o="urn:schemas-microsoft-com:office:office" xmlns:w="urn:schemas-microsoft-com:office:word" xmlns="http://www.w3.org/TR/REC-html40"><head><meta charset="utf-8"><title>${
      title || 'document'
    }</title><style>${styles}</style></head><body><div class="WordSection1">${metadataSection}${html}</div></body></html>`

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

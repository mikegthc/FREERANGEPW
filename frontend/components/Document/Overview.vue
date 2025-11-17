<template>
  <DocumentSection
    title="Overview"
    id="document_overview"
    v-show="previewState || mode === 'edit'">
    <template v-slot:icon>
      <LucideMenuSquare
        :stroke-width="1"
        :size="16" />
    </template>
    <template
      v-slot:button
      v-if="showBriefId">
      <div>
        <a
          :href="`/documents/${documentId}`"
          target="_blank"
          rel="noopener noreferrer"
          class="text-sm text-muted-foreground shrink-0 cursor-pointer hover:text-foreground transition-colors flex items-center gap-1 group">
          <span>Brief ID#: SB-{{ documentId }}</span>
          <LucideExternalLink
            class="lucide lucide-external-link w-3.5 h-3.5 opacity-0 group-hover:opacity-100 transition-opacity" />
        </a>
      </div>
    </template>
    <div
      class="color-bg p-4 rounded-lg shadow-sm-strong"
      v-if="!loading && data">
      <DocumentEditSection
        v-if="data?.section_text"
        :section-title="sectionTitle || 'Overview'"
        :editText="data?.section_text.trim()"
        :mode="mode"
        :previewState="previewState"
        @update:preview-state="updatePreviewState"
        @update:section-title="updateSectionTitle"
        section="overview" />
    </div>
    <DocumentSectionLoader
      v-if="loading"
      title="Overview is loading... " />
    <Separator
      class="print:hidden mt-12"
      v-if="mode === 'edit' || data?.display" />
  </DocumentSection>
</template>

<script lang="ts" setup>
import { LucideExternalLink, LucideMenuSquare } from 'lucide-vue-next'

const props = defineProps<{
  data: DocumentOverview | null
  documentId: string
  source?: string
  loading: boolean
  mode: string
}>()

const previewState = ref(props.data?.display ?? false)
const sectionTitle = ref('Overview') // Default title

// Initialize values when props change
watch(props, (newProps) => {
  if (newProps.data && newProps.data.display) {
    previewState.value = newProps.data.display
  }
  if (newProps.data?.heading) {
    sectionTitle.value = newProps.data.heading
  }
})

const updatePreviewState = (newState: boolean) => {
  previewState.value = newState
}

const updateSectionTitle = (newTitle: string) => {
  sectionTitle.value = newTitle
}

const mode = computed(() => props.mode)

const showBriefId = computed(() => {
  return (
    props.mode === 'preview' && props.documentId && props.source === 'content'
  )
})
</script>

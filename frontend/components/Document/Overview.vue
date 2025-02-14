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
    <div
      class="color-bg p-4 rounded-lg shadow-sm-strong"
      v-if="!loading && data">
      <DocumentEditSection
        v-if="data?.section_text"
        section-title="Section"
        :editText="data?.section_text.trim()"
        :mode="mode"
        :previewState="previewState"
        @update:preview-state="updatePreviewState"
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
import { LucideMenuSquare } from 'lucide-vue-next'

const props = defineProps<{
  data: DocumentOverview | null
  loading: boolean
  mode: string
}>()

const previewState = ref(false)

watch(
  props,
  async (newProps) => {
    if (newProps.data && newProps.data.display) {
      previewState.value = newProps.data.display
    }
  },
  { once: true }
)

const updatePreviewState = (newState: boolean) => {
  previewState.value = newState
}
const mode = computed(() => props.mode)
</script>

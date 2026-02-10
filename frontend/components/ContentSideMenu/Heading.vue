<template>
  <div class="flex flex-col h-full">
    <div class="flex p-4 items-center gap-2 self-stretch border-b color-border">
      <LucideHeading1 class="w-4 h-4" />
      <span class="text-sm font-semibold flex-1">Headlines</span>
      <button
        @click="emit('onClose')"
        class="px-2"
        aria-label="Close Headings Side Menu">
        <LucideX class="w-4 h-4" />
      </button>
    </div>
    <div class="flex p-2 flex-col items-start self-stretch overflow-auto">
      <Tabs
        default-value="outline"
        class="w-full">
        <TabsList class="w-full flex items-stretch">
          <TabsTrigger
            class="flex-1 text-primary"
            value="outline">
            Current Page
          </TabsTrigger>
          <TabsTrigger
            class="flex-1 text-primary"
            value="ai-outline">
            AI Outline
          </TabsTrigger>
          <TabsTrigger
            class="flex-1 text-primary"
            value="competitors">
            Competitors
          </TabsTrigger>
        </TabsList>
        <TabsContent value="outline">
          <ContentSideMenuHeadingOutline />
        </TabsContent>
        <TabsContent value="ai-outline">
          <ContentSideMenuHeadingAIOutline />
        </TabsContent>
        <TabsContent value="competitors">
          <ContentSideMenuHeadingCompetitors />
        </TabsContent>
      </Tabs>
    </div>
  </div>
</template>

<script lang="ts" setup>
import { LucideHeading1, LucideX } from 'lucide-vue-next'

const emit = defineEmits(['onClose'])

const currentHeadingStructure = ref<OutlineHeading[]>([])

const collectHeadings = () => {
  const editor = document.getElementById('tiptap_editor')

  if (!editor) {
    return
  }

  const headings: OutlineHeading[] = []
  editor.querySelectorAll('h1, h2, h3, h4, h5, h6').forEach((node) => {
    const text = node.textContent?.trim()
    const level = Number(node.tagName.replace('H', ''))

    if (!text || Number.isNaN(level)) {
      return
    }

    headings.push({ text, level })
  })

  currentHeadingStructure.value = headings
}

if (import.meta.client) {
  onMounted(() => {
    nextTick(collectHeadings)
  })
}

provide('currentHeadingStructure', currentHeadingStructure)
</script>

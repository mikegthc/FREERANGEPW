<template>
  <div class="flex flex-col h-full">
    <div
      class="flex p-4 items-center gap-2 self-stretch border-b border-zinc-200">
      <LucideHeading1 class="w-4 h-4" />
      <span class="text-sm font-semibold flex-1">Headlines</span>
      <button
        @click="emit('onClose')"
        class="px-2">
        <LucideX class="w-4 h-4" />
      </button>
    </div>
    <div class="flex p-2 flex-col items-start self-stretch overflow-auto">
      <Tabs
        default-value="outline"
        class="w-full">
        <TabsList class="w-full flex items-stretch">
          <TabsTrigger
            class="flex-1"
            value="outline">
            Outline
          </TabsTrigger>
          <TabsTrigger
            class="flex-1"
            value="competitors">
            Competitors
          </TabsTrigger>
        </TabsList>
        <TabsContent value="outline">
          <ContentSideMenuHeadingOutline />
        </TabsContent>
        <TabsContent value="competitors">
          <ContentSideMenuHeadingCompetitors />
        </TabsContent>
      </Tabs>
    </div>
  </div>
</template>

<script lang="ts" setup>
import { LucideCopy, LucideHeading1, LucideX } from 'lucide-vue-next'
import { useContentStore } from '~/store/content'

const emit = defineEmits(['onClose'])

const { keywordsAnalysis } = useContentStore()

const copyToClipboard = (text: string) => {
  navigator.clipboard.writeText(text)
}

const getHeadingColorClasses = (type: string) => {
  const headingLevel = type.substring(1, 2)

  switch (headingLevel) {
    case '1':
      return 'text-emerald-700 border-green-200 bg-green-50'
      break
    case '2':
      return 'text-yellow-700 border-yellow-200 bg-yellow-50'
      break
    case '3':
      return 'text-blue-600 border-blue-200 bg-blue-50'
      break
    default:
      return 'border-zinc-200 bg-zinc-50'
  }
}
</script>

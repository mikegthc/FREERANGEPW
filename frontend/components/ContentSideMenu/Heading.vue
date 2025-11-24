<template>
  <div class="flex flex-col h-full">
    <div class="flex p-4 items-center gap-2 self-stretch border-b color-border">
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
            Content Outline
          </TabsTrigger>
          <TabsTrigger
            class="flex-1"
            value="ai-outline">
            AI Outline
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
</script>

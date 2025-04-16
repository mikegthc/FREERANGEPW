<template>
  <div class="relative">
    <TooltipProvider v-if="!rowsSelected">
      <Tooltip>
        <TooltipTrigger as-child>
          <Button
            variant="ghost"
            class="cursor-pointer text-xs color-text-muted px-1"
            @click="emit('buttonClick')">
            Keyword
          </Button>
        </TooltipTrigger>
        <TooltipContent class="w-72 py-2 px-3">
          <p>
            <strong>Selected</strong>
            <br />
            Keywords selected for inclusion in your content strategy. Using
            these keywords in your content can help improve visibility and
            performance in search engine results.
          </p>
          <TooltipArrow
            class="fill-black"
            :width="8" />
        </TooltipContent>
      </Tooltip>
    </TooltipProvider>
    <div
      v-else
      class="flex items-center gap-4">
      <Button
        :variant="'link'"
        class="p-0 h-9 text-blue-500 hover:no-underline"
        @click="processSelectedKeywords(true)">
        Add Keyword(s)
      </Button>
      <Button
        :variant="'link'"
        class="p-0 h-9 text-blue-500 hover:no-underline"
        @click="processSelectedKeywords(false)">
        Remove Keyword(s)
      </Button>
    </div>
  </div>
</template>

<script lang="ts" setup>
const { rowsSelected } = defineProps(['rowsSelected'])

const emit = defineEmits(['buttonClick', 'processSelectedKeywords'])

const processSelectedKeywords = (status: boolean) => {
  emit('processSelectedKeywords', status)
}
</script>

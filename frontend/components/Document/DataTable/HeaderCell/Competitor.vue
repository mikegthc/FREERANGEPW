<template>
  <TooltipProvider v-if="competitor">
    <Tooltip>
      <TooltipTrigger as-child>
        <div
          class="flex flex-col items-around justify-end gap-4 h-12 relative font-normal">
          <div
            class="w-16 h-4 -rotate-90 relative bottom-2 text-nowrap text-xs -left-4 hidden">
            <a
              :href="competitor.url"
              target="_blank">
              {{ competitor.name.replace(/^(www\.)/, '').substring(0, 7) }}...
            </a>
          </div>
          <Button
            variant="ghost"
            class="cursor-pointer text-xs color-text-muted px-1 w-8"
            :aria-label="`${competitor.name} ranked at position ${competitor.position}`">
            #{{ competitor.position }}
          </Button>
        </div>
      </TooltipTrigger>
      <TooltipContent class="text-xs w-72">
        <p class="mb-4">
          <strong>Ranked #{{ competitor.position }}</strong>
          in Search results for the focus keyword.
        </p>
        <p class="mb-4 break-words">
          <strong>URL:</strong>
          <a
            :href="competitor.url"
            target="_blank"
            class="underline">
            {{ competitor.url }}
          </a>
        </p>
        <p>
          <strong>Keyword Usage:</strong>
          Displays how many times the specified keyword is used on this page.
        </p>
        <TooltipArrow
          class="fill-black"
          :width="8" />
      </TooltipContent>
    </Tooltip>
  </TooltipProvider>
</template>

<script setup>
const { competitor } = defineProps(['competitor'])
</script>

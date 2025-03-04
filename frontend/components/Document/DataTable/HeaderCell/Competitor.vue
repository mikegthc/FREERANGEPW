<template>
  <TooltipProvider v-if="competitor">
    <Tooltip>
      <TooltipTrigger as-child>
        <div class="text-center">
          #{{ competitor.position }}
          <br />
          <span class="text-xs font-normal">
            <a
              :href="competitor.url"
              target="_blank"
              class="underline">
              {{ competitor.name.replace(/^(www\.)/, '').substring(0, 5) }}
            </a>
          </span>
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

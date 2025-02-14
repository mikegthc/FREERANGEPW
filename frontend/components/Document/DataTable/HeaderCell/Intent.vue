<template>
  <div class="text-center relative">
    <TooltipProvider>
      <Tooltip>
        <TooltipTrigger as-child>
          <Button
            variant="ghost"
            class="cursor-pointer text-xs color-text-muted px-1"
            @click="emit('buttonClick')">
            Intents
          </Button>
        </TooltipTrigger>
        <TooltipContent class="w-72 py-2 px-3">
          <p>
            <strong>Intents</strong>
            <br />
            The goal behind a user's search query in a search engine. Search
            engine algorithms interpret intents to provide relevant results and
            display appropriate SERP features.
          </p>
          <TooltipArrow
            class="fill-black"
            :width="8" />
        </TooltipContent>
      </Tooltip>
    </TooltipProvider>
  </div>
</template>

<script setup>
const emit = defineEmits(['buttonClick'])
</script>

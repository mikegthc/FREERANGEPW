<template>
  <div class="text-center relative">
    <TooltipProvider>
      <Tooltip>
        <TooltipTrigger as-child>
          <Button
            variant="ghost"
            class="cursor-pointer text-xs color-text-muted px-1"
            @click="emit('buttonClick')">
            Suggested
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
  </div>
</template>

<script setup>
const emit = defineEmits(['buttonClick'])
</script>

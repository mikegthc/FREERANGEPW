<template>
  <div class="text-center relative">
    <TooltipProvider>
      <Tooltip>
        <TooltipTrigger as-child>
          <Button
            variant="ghost"
            class="cursor-pointer text-xs color-text-muted px-1"
            @click="emit('buttonClick')">
            Score
          </Button>
        </TooltipTrigger>
        <TooltipContent class="w-72 py-2 px-3">
          <p>
            <strong>Keyword Score %</strong>
            <br />
            Higher scores indicate better alignment with your content strategy
            and SEO goals.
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

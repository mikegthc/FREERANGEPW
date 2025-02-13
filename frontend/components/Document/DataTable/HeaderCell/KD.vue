<template>
  <div class="text-left relative">
    <TooltipProvider>
      <Tooltip>
        <TooltipTrigger as-child>
          <Button
            variant="ghost"
            class="cursor-pointer text-xs color-text-muted px-1"
            @click="emit('buttonClick')">
            KD %
          </Button>
        </TooltipTrigger>
        <TooltipContent class="w-72 py-2 px-3">
          <p>
            <strong>Keyword Difficulty %</strong>
            <br />
            Indicates the level of effort required for a website to rank in
            Google’s top 10 results for a specific keyword. A higher percentage
            means achieving top rankings will be more challenging.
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

<template>
  <div class="text-center relative">
    <TooltipProvider>
      <Tooltip>
        <TooltipTrigger as-child>
          <Button
            variant="ghost"
            class="cursor-pointer text-xs color-text-muted px-1"
            @click="emit('buttonClick')">
            Volume
          </Button>
        </TooltipTrigger>
        <TooltipContent class="w-72 py-2 px-3">
          <p>
            <strong>Search Volume</strong>
            <br />
            The typical number of searches performed each month for a given
            keyword over the past year. You can use the sort icon to organize
            results in ascending or descending order.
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

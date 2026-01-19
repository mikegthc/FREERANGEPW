<template>
  <div>
    <TooltipProvider>
      <Tooltip>
        <TooltipTrigger as-child>
          <div class="cursor-default">
            {{ value }}
          </div>
        </TooltipTrigger>
        <TooltipContent>
          <p>{{ keyword }} used {{ value }} times in {{ competitor.name }}</p>
        </TooltipContent>
      </Tooltip>
    </TooltipProvider>
  </div>
</template>

<script setup lang="ts">
const { value, competitor, keyword } = defineProps([
  'value',
  'competitor',
  'keyword'
])
</script>

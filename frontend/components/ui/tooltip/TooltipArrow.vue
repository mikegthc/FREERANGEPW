<script setup lang="ts">
import { TooltipArrow, type TooltipArrowProps } from 'radix-vue'

const props = defineProps<TooltipArrowProps>()
</script>

<template>
  <TooltipArrow v-bind="props">
    <slot />
  </TooltipArrow>
</template>

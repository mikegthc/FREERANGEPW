<template>
  <div
    class="relative h-2 w-full overflow-hidden rounded-full bg-secondary"
    role="progressbar"
    :aria-valuemin="0"
    :aria-valuemax="100"
    :aria-valuenow="value">
    <div
      class="h-full w-full flex-1 bg-primary transition-all"
      :style="{ transform: `translateX(-${100 - (value || 0)}%)` }" />
  </div>
</template>

<script setup lang="ts">
defineProps<{
  value?: number
}>()</script> 
<template>
  <div class="flex p-4 flex-col gap-6 color-bg items-center">
    <div class="py-12 px-4 flex flex-col justify-center items-center gap-2">
      <LucideLoaderCircle
        class="animate-spin"
        :size="40"
        :stroke-width="1" />
      <div class="color-text-muted text-xs">{{ title }}</div>
    </div>
  </div>
</template>

<script lang="ts" setup>
import { LucideLoaderCircle } from 'lucide-vue-next'

const props = defineProps(['title'])
</script>

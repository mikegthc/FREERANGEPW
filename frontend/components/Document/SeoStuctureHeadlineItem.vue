<template>
  <div class="flex gap-1">
    <span class="color-text-muted">{{ hierarchyLines }}</span>
    <span
      class="uppercase"
      :class="headlineClass">
      {{ headline.type }}
    </span>
    <span>{{ headline.text }}</span>
  </div>
</template>

<script lang="ts" setup>
const props = defineProps<{
  headline: SEOStructureHeadline
}>()

const hierarchyLines = computed(() => {
  const linesCountList = {
    h1: 0,
    h2: 1,
    h3: 2,
    h4: 3,
    h5: 4,
    h6: 5
  }
  const linesCount =
    linesCountList[props.headline.type as keyof typeof linesCountList] || 0

  return '-'.repeat(linesCount)
})

const headlineClass = computed(() => {
  const headlineClassList = {
    h1: 'color-text-success',
    h2: 'color-text-warning',
    h3: 'color-text-info'
  }

  return (
    headlineClassList[props.headline.type as keyof typeof headlineClassList] ||
    'color-text-disabled'
  )
})
</script>

<style></style>

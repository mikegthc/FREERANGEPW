<template>
  <div
    class="flex h-14 p-3 justify-between items-center self-stretch border-b border-zinc-200">
    <div>{{ homeTitle }}</div>
    <div class="flex justify-end items-center gap-2">
      <DocumentCreateForm />
    </div>
  </div>
</template>

<script setup lang="ts">
const route = useRoute()

const homeTitle = computed(() => {
  return route.query.page === 'content_optimizer'
    ? 'Content Optimizer'
    : 'SEO Brief'
})
</script>

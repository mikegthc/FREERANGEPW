<template>
  <div
    class="flex h-14 px-6 py-3 justify-between items-center self-stretch border-b color-border">
    <div>{{ homeTitle }}</div>
    <div class="flex justify-end items-center gap-2">
      <DocumentContentCreateForm v-if="activePage === 'content_optimizer'" />
      <DocumentCreateForm v-else />
      <ThemeToggle v-if="runtimeConfig.public.enableThemeSwitch"/>
    </div>
  </div>
</template>

<script setup lang="ts">
const runtimeConfig = useRuntimeConfig()

const props = defineProps<{
  activePage: string | undefined
}>()

const homeTitle = computed(() => {
  return props.activePage === 'content_optimizer'
    ? 'Content Optimizer'
    : 'SEO Brief'
})
</script>

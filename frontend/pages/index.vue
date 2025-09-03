<template>
  <div class="flex items-start flex-1 self-stretch bg-white">
    <HomeSidebar :activePage="activePage" />

    <div class="flex flex-col items-start flex-1 self-stretch h-screen">
      <HomeHeader :activePage="activePage" />
      <div class="p-6 self-stretch">
        <DocumentIndexDataTable v-if="activePage === 'seo_brief'" />
        <DocumentContentDataTable v-if="activePage === 'content_optimizer'" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
const route = useRoute()
const activePage = computed(() => {
  return route.query.page === 'content_optimizer'
    ? 'content_optimizer'
    : 'seo_brief'
})
</script>

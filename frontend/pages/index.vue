<template>
  <div class="flex items-start flex-1 self-stretch color-bg">
    <HomeSidebar />

    <div
      class="flex flex-col items-start flex-1 self-stretch h-screen overflow-y-auto">
      <HomeHeader :activePage="activePage" />
      <div class="p-6 self-stretch">
        <DocumentIndexDataTable :mode="activePage" />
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

const redirectCookie = useCookie('redirect')
if (redirectCookie.value) {
  navigateTo(redirectCookie.value)
  redirectCookie.value = null
}
</script>

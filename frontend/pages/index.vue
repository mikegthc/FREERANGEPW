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

const baseTitle = 'Allianz SEO Brief'
const metaTitle = ref(
  activePage.value === 'seo_brief'
    ? 'SEO Brief Dashboard'
    : 'Content Optimizer Dashboard'
)
const metaDescription = ref(
  activePage.value === 'seo_brief'
    ? 'Access your SEO briefs dashboard.'
    : 'Access your content optimization dashboard.'
)

// Update meta when route query (page) changes
watch(
  () => route.query.page,
  () => {
    metaTitle.value =
      activePage.value === 'seo_brief'
        ? 'SEO Brief Dashboard'
        : 'Content Optimizer Dashboard'
    metaDescription.value =
      activePage.value === 'seo_brief'
        ? 'Access your SEO briefs dashboard.'
        : 'Access your content optimization dashboard.'
  },
  { immediate: false }
)

useHead({
  title: computed(() =>
    metaTitle.value ? `${metaTitle.value} | ${baseTitle}` : baseTitle
  ),
  meta: [
    {
      name: 'description',
      content: computed(() => metaDescription.value)
    }
  ]
})

const redirectCookie = useCookie('redirect')
if (redirectCookie.value) {
  navigateTo(redirectCookie.value)
  redirectCookie.value = null
}
</script>

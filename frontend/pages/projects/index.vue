<template>
  <div class="flex items-start flex-1 self-stretch color-bg">
    <HomeSidebar />

    <div
      class="flex flex-col items-start flex-1 self-stretch h-screen overflow-y-auto">
      <div
        class="flex h-14 px-6 py-3 justify-between items-center self-stretch border-b color-border">
        <div>{{ 'Projects' }}</div>
        <div class="flex justify-end items-center gap-2">
          <ProjectCreateForm
            ref="projectCreateFormRef"
            @modal-closed="clearRename"
            :project="projectToEdit" />
          <ThemeToggle v-if="runtimeConfig.public.enableThemeSwitch" />
        </div>
      </div>
      <div class="p-6 self-stretch">
        <ProjectIndexDataTable @rename="handleRename" />
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
const runtimeConfig = useRuntimeConfig()

const route = useRoute()
const activePage = computed(() => {
  return route.query.page === 'content_optimizer'
    ? 'content_optimizer'
    : 'seo_brief'
})

// Set page meta tags
useMeta({
  title: 'Projects Dashboard',
  description: 'Access your projects dashboard. .'
})

const redirectCookie = useCookie('redirect')
if (redirectCookie.value) {
  navigateTo(redirectCookie.value)
  redirectCookie.value = null
}

const projectToEdit = ref<Project | null>(null)
const handleRename = (project: Project) => {
  projectToEdit.value = project
}

const clearRename = () => {
  projectToEdit.value = null
}
</script>

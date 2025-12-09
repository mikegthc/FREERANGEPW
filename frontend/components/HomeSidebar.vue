<template>
  <div
    class="flex flex-col w-64 h-screen justify-between items-start border-r color-border color-bg-subtle text-sm">
    <!-- LOGO -->
    <div class="p-4 self-stretch">
      <a
        href="/"
        class="flex flex-start items-center gap-3">
        <img
          class="h-9"
          :src="alternativeLogoImageUrl"
          :alt="altText" />
        <span class="font-semibold">{{ logoText }}</span>
      </a>
    </div>

    <!-- NAVS -->
    <div class="flex flex-col items-start flex-1 self-stretch pt-2">
      <nav class="flex flex-col items-start gap-1 self-stretch p-4 pb-4">
        <NuxtLink
          to="/?page=seo_brief"
          class="flex py-2 px-3 items-center self-stretch gap-2 rounded-md hover:color-bg-elevated"
          :class="{ 'color-bg-elevated': activePage === 'seo_brief' }">
          <LucideFileChartColumn
            :size="16"
            class="shrink-0" />
          SEO Briefs
        </NuxtLink>
        <NuxtLink
          to="/?page=content_optimizer"
          class="flex py-2 px-3 items-center self-stretch gap-2 rounded-md hover:color-bg-elevated"
          :class="{ 'color-bg-elevated': activePage === 'content_optimizer' }">
          <LucideFileEdit
            :size="16"
            class="shrink-0" />
          Content Optimizer
        </NuxtLink>
        <NuxtLink
          to="/projects"
          class="flex py-2 px-3 items-center self-stretch gap-2 rounded-md hover:color-bg-elevated"
          :class="{ 'color-bg-elevated': activePage === 'projects' }">
          <LucideFolder
            :size="16"
            class="shrink-0" />
          Projects
        </NuxtLink>
      </nav>
    </div>

    <!-- USER -->
    <div
      class="flex flex-col justify-end items-center self-stretch p-4 border-t border-t-zinc-200">
      <AppHeaderProfile />
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  LucideFileChartColumn,
  LucideFileEdit,
  LucideFolder
} from 'lucide-vue-next'

/* Logo */
const runtimeConfig = useRuntimeConfig()
const environment = runtimeConfig.public.environment

const logoImageUrl = computed(() => {
  return environment === 'development'
    ? '/assets/images/digital-loop.webp'
    : '/assets/images/allianz_logo_blue.svg'
})

const alternativeLogoImageUrl = computed(() => {
  return environment === 'development'
    ? '/assets/images/digital-loop-alternative.webp'
    : '/assets/images/allianz_logo_mark.svg'
})

const altText = computed(() => {
  return environment === 'development' ? 'Digital Loop Logo' : 'Allianz Logo'
})

const logoText = computed(() => {
  return environment === 'development' ? 'Digital Loop' : 'Allianz'
})

/*Active page */
const route = useRoute()
const activePage = computed(() => {
  if (route.name === 'projects') {
    return 'projects'
  }

  return route.query.page === 'content_optimizer'
    ? 'content_optimizer'
    : 'seo_brief'
})
</script>

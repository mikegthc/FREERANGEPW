<template>
  <div
    class="color-bg w-full fixed top-0 left-0 z-10 flex justify-between align-center py-2 px-6 w-100 border-b shadow-sm h-14">
    <div class="flex gap-2 items-center align-center min-w-[300px]">
      <NuxtLink to="/">
        <img
          class="h-7"
          src="~/assets/images/allianz_logo_blue.svg"
          v-if="!isDocumentsRoute"
          alt="Allianz" />
        <img
          class="h-7"
          src="~/assets/images/allianz_logo_mark.svg"
          v-else
          alt="Allianz" />
      </NuxtLink>
      <div id="header_left"></div>
    </div>
    <div class="flex-1 flex justify-center">
      <div
        id="header_center"
        class="w-full max-w-[300px] flex justify-center items-center">
        <NavLinks />
      </div>
    </div>
    <div class="flex gap-2 items-center min-w-[300px] justify-end">
      <ThemeToggle />
      <div id="header_right"></div>
    </div>
  </div>
</template>

<script setup lang="ts">
import ThemeToggle from '~/components/ThemeToggle.vue'
import NavLinks from '~/components/NavLinks.vue'

const route = useRoute()
const isDocumentsRoute = computed(() => {
  return route.path.startsWith('/documents')
})
</script>

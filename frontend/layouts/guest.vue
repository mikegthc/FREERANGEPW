<template>
  <div class="h-[100dvh] flex flex-col relative gap-2">
    <div class="h-full grid grid-cols-1 md:grid-cols-2 gap-0">
      <div
        class="bg-zinc-900 p-7 left-hero flex-col justify-between items-start hidden md:flex">
        <img
          class="h-8 logo-dark-filter"
          :src="logoImageUrl"
          :alt="altText" />
        <div class="color-text-onColor text-xl"></div>
      </div>
      <div
        class="flex flex-col justify-center items-center relative"
        :class="{ 'bg-zinc-900': colorMode.value === 'dark' }">
        <div
          class="w-full flex justify-between items-center px-6 py-4 absolute top-0 left-0">
          <img
            class="h-8 md:hidden"
            :class="{ 'logo-dark-filter': colorMode.value === 'dark' }"
            :src="logoImageUrl"
            :alt="altText" />
          <div class="hidden md:block"></div>
          <ThemeToggle v-if="runtimeConfig.public.enableThemeSwitch"/>
        </div>
        <slot />
      </div>
    </div>
  </div>
  <Toaster />
</template>

<script setup lang="ts">
import Toaster from '@/components/ui/toast/Toaster.vue'

const runtimeConfig = useRuntimeConfig()
const colorMode = useColorMode()
const environment = runtimeConfig.public.environment

const logoImageUrl = computed(() => {
  return environment === 'development'
    ? '/assets/images/digital-loop-white.webp'
    : '/assets/images/allianz_logo_blue.svg'
})

const altText = computed(() => {
  return environment === 'development' ? 'Digital Loop Logo' : 'Allianz Logo'
})
</script>

<style lang="scss" scoped>
.left-hero {
  background-repeat: no-repeat;
  background-image: url('~/assets/images/mark-fsp.svg');
}

.logo-dark-filter {
  filter: brightness(0) invert(1);
}
</style>

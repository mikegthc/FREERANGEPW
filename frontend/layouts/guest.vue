<template>
  <div class="h-screen grid grid-cols-1 md:grid-cols-2 gap-0">
    <div
      class="color-bg-primary p-7 left-hero flex-col justify-between items-start hidden md:flex">
      <img
        class="h-8"
        :src="logoImageUrl"
        :alt="altText" />
      <div class="color-text-onColor text-xl"></div>
    </div>
    <div class="flex flex-col justify-center items-center">
      <slot />
    </div>
  </div>
  <Toaster />
</template>

<script setup lang="ts">
import Toaster from '@/components/ui/toast/Toaster.vue'
const runtimeConfig = useRuntimeConfig()
const environment = runtimeConfig.public.environment
console.log(runtimeConfig)
const logoImageUrl = computed(() => {
  return environment === 'development'
    ? '/assets/images/digital-loop-white.webp'
    : '/assets/images/allianz.svg'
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
</style>

<template>
  <div class="h-screen grid grid-cols-1 md:grid-cols-2 gap-0">
    <div
      class="color-bg-primary p-7 left-hero flex-col justify-between items-start hidden md:flex">
      <img
        class="h-8"
        src="~/assets/images/allianz.svg"
        alt="Allianz Logo White" />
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
</script>

<style lang="scss" scoped>
.left-hero {
  background-repeat: no-repeat;
  background-image: url('~/assets/images/mark-fsp.svg');
}
</style>

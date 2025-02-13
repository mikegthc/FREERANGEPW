<template>
  <div class="h-screen grid grid-cols-2 gap-0">
    <div
      class="color-bg-primary p-7 left-hero flex flex-col justify-between items-start">
      <img
        class="h-8"
        src="~/assets/images/allianz.svg"
        alt="Allianz Logo White" />
      <div class="color-text-onColor text-xl">
        "Successful SEO begins with valuable content for the user."
        <br />
        — Neil Patel
      </div>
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
  background-image: url('~/assets/images/mark-fsp.svg');
}
</style>

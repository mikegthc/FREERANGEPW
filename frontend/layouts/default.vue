<template>
  <div class="color-bg-subtle min-h-screen">
    <AppHeader class="print:hidden" />
    <article class="color-bg-subtle mt-14 print:bg-white">
      <slot />
    </article>
    <Footer/>
  </div>
  <Toaster />
</template>

<script setup lang="ts">
import Toaster from '@/components/ui/toast/Toaster.vue'
import Footer from '@/components/Footer.vue'
</script>

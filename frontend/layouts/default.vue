<template>
  <div class="color-bg-subtle min-h-screen">
    <article class="print:bg-white">
      <slot />
    </article>
  </div>
  <Toaster />
</template>

<script setup lang="ts">
import Toaster from '@/components/ui/toast/Toaster.vue'
import Footer from '@/components/Footer.vue'
</script>

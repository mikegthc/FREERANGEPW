<template>
  <div class="color-bg-subtle min-h-screen w-full max-w-full overflow-x-hidden">
    <main class="print:bg-white w-full max-w-full">
      <slot />
    </main>
  </div>
  <Toaster />
</template>

<script setup lang="ts">
import Toaster from '@/components/ui/toast/Toaster.vue'
import Footer from '@/components/Footer.vue'
</script>

<template>
  <div>
    <NuxtLayout>
      <NuxtPage />
    </NuxtLayout>
  </div>
</template>

<script setup>
// This ensures the color-mode class is applied to the HTML element
const colorMode = useColorMode()

useHead({
  htmlAttrs: {
    class: computed(() => colorMode.value)
  }
})
</script>

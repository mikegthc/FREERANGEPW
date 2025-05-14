<template>
  <div>
    <LoginForm />
    <LibraryTipTapEditor v-model="content" />
  </div>
</template>

<script setup lang="ts">
definePageMeta({
  layout: 'guest'
})

const content =
  '<p>A Vue.js wrapper component for Tiptap to use <code>v-model</code>.</p>'
</script>

<style scoped></style>

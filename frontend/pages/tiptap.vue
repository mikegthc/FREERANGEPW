<template>
  <div class="container max-w-[96rem] h-screen">
    <div class="p-6">
      <div class="w-full">
        <ClientOnly>
          <LibraryTipTapEditor v-model="content" />
        </ClientOnly>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
const content =
  '<p>A Vue.js wrapper component for Tiptap to use <code>v-model</code>.</p>'
</script>

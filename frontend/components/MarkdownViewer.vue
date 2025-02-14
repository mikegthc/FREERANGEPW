<template>
  <VueShowdown
    class="markdown_viewer"
    v-if="markdown"
    :markdown="markdown.trim()" />
</template>

<script lang="ts" setup>
import { VueShowdown } from 'vue-showdown'

const { markdown } = defineProps(['markdown'])
</script>

<style></style>

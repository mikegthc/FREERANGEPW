<template>
  <div class="text-left truncate max-w-[300px]">
    <a
      :href="url"
      target="_blank"
      class="hover:underline text-blue-600 dark:text-blue-400"
      :title="url"
      @click.stop>
      {{ displayUrl }}
    </a>
  </div>
</template>

<script setup lang="ts">
interface StatusColorMap {
  completed: string
  completed_with_warnings: string
  processing: string
  failed: string
  not_started: string
  [key: string]: string
}

const { url } = defineProps(['url'])

let displayUrl = 'Not set'
if (url) {
  try {
    const parsedUrl = new URL(url)
    displayUrl = parsedUrl.pathname.replace(/^\//, '') || parsedUrl.hostname
    console.log('Parsed URL:', { original: url, display: displayUrl })
  } catch (e) {
    console.warn('Failed to parse URL:', url, e)
    displayUrl = url
  }
}
</script>

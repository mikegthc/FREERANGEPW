<template>
  <div class="flex items-center">
    <Button
      variant="ghost"
      size="icon"
      @click="toggleTheme"
      class="relative h-8 w-8 rounded-full"
      :aria-label="`Switch to ${nextMode} mode`"
      :title="`Switch to ${nextMode} mode`"
    >
      <Sun v-if="colorMode.value === 'dark'" class="h-4 w-4" />
      <Moon v-else class="h-4 w-4" />
      <span class="sr-only">Toggle theme</span>
    </Button>
  </div>
</template>

<script setup lang="ts">
import { Sun, Moon } from 'lucide-vue-next'
import { Button } from '~/components/ui/button'

const colorMode = useColorMode()

const nextMode = computed(() => {
  return colorMode.value === 'dark' ? 'light' : 'dark'
})

function toggleTheme() {
  colorMode.preference = nextMode.value
}
</script>

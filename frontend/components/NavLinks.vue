<template>
  <nav>
    <ul class="flex gap-4 text-sm">
      <li>
        <NuxtLink to="/" class="text-gray-600 hover:text-blue-600 font-medium" :class="{ 'text-blue-600': isHome }">
          Home
        </NuxtLink>
      </li>
      <li>
        <NuxtLink to="/monitoring" class="text-gray-600 hover:text-blue-600 font-medium" :class="{ 'text-blue-600': isMonitoring }">
          Monitoring
        </NuxtLink>
      </li>
    </ul>
  </nav>
</template>

<script setup>
import { useRoute } from 'vue-router'
import { computed } from 'vue'

const route = useRoute()

const isHome = computed(() => route.path === '/')
const isMonitoring = computed(() => route.path.startsWith('/monitoring'))
</script> 
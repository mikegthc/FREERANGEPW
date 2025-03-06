<template>
  <div class="flex gap-1">
    <div
      class="flex gap-3 pl-4 items-center"
      v-if="computedStatus === 'processing'">
      <Loader2Icon
        class="h-5 w-5 color-icon-muted flex-shrink-0 animate-spin"
        :stroke-width="1"
        :size="20" />
      <div class="font-medium max-w-[500px] truncate block">
        {{ doc.title }}
        <br />
        <span class="font-normal text-xs">
          Documents are loading. Please wait. This may take up to 5 minutes.
        </span>
      </div>
    </div>
    <div
      class="flex gap-3 pl-4"
      v-else>
      <component
        :is="getDocumentIcon()"
        class="h-5 w-5 color-icon-muted flex-shrink-0"
        :strokeWidth="1"
        :size="20" />
      <a
        class="hover:underline font-medium max-w-[300px] truncate block"
        :href="`/documents/${doc.id.toString()}`"
        :title="doc.title">
        {{ doc.title }}
      </a>
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  Loader2Icon,
  LucideFileText,
  LucideNewspaper,
  LucideShoppingBag
} from 'lucide-vue-next'

interface StatusColorMap {
  completed: string
  completed_with_warnings: string
  processing: string
  failed: string
  not_started: string
  [key: string]: string
}

const { doc } = defineProps(['doc'])

const now = ref(new Date())
const createdDate = new Date(doc.created_at)
const minutesToComplete = 5

let intervalId: any = null

// Compute difference in minutes
const diffInMinutes = computed(() => {
  return (now.value.getTime() - createdDate.getTime()) / (1000 * 60)
})

// Compute difference in minutes
const computedStatus = computed(() => {
  if (diffInMinutes.value < minutesToComplete) {
    return 'processing'
  }
  return doc.status
})

// Function to start interval
const startInterval = () => {
  intervalId = setInterval(() => {
    now.value = new Date()
    if (diffInMinutes.value > minutesToComplete) {
      clearInterval(intervalId) // Stop updating once >5 minutes
    }
  }, 5000)
}

onMounted(startInterval)

onUnmounted(() => {
  if (intervalId) {
    clearInterval(intervalId)
  }
})

const getDocumentIcon = () => {
  const iconMap = {
    advisory: LucideFileText,
    blog: LucideNewspaper,
    product: LucideShoppingBag
  }
  return iconMap[doc.page_type as keyof typeof iconMap] || LucideFileText
}
</script>

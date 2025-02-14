<template>
  <div class="flex gap-1 text-center">
    <TooltipProvider>
      <Tooltip>
        <TooltipTrigger as-child>
          <button
            class="flex gap-2"
            @click="changeSuggestedState">
            <component
              :is="iconComponent"
              :size="iconSize"
              :strokeWidth="1"
              :fill="iconFill"
              :class="iconClass" />

            <span
              :class="labelClass"
              v-if="isAISuggested || isSuggested">
              {{ labelText }}
            </span>
          </button>
        </TooltipTrigger>
        <TooltipContent
          class="py-2 px-3"
          :side="'right'">
          <p>
            {{ tooltipText }}
          </p>
          <TooltipArrow
            class="fill-black"
            :width="8" />
        </TooltipContent>
      </Tooltip>
    </TooltipProvider>
  </div>
</template>

<script setup lang="ts">
import { LucideCheckCircle2, LucideListPlus } from 'lucide-vue-next'
import { useToast } from '@/components/ui/toast'

const { toast } = useToast()

const { suggestion } = defineProps(['suggestion'])

const isAISuggested = ref<boolean>(false)
const isSuggested = ref<boolean>(false)

onMounted(() => {
  isAISuggested.value = suggestion.ai_suggested
  isSuggested.value = suggestion.suggested
})

const iconComponent = computed(() => {
  if (isSuggested.value) {
    return LucideCheckCircle2
  }
  return LucideListPlus
})

const iconSize = computed(() => (isSuggested.value ? 25 : 20))

const iconFill = computed(() => {
  if (isAISuggested.value && isSuggested.value) {
    return '#9333EA'
  }
  if (isSuggested.value) {
    return '#2563EB'
  }
  return undefined
})

const iconClass = computed(() => {
  if (isSuggested.value) {
    return 'text-white cursor-pointer w-6 h-6'
  }
  return 'color-icon-disabled cursor-pointer w-6 h-6'
})

const labelClass = computed(() => {
  if (isAISuggested.value) {
    return 'text-xs color-text-magic color-bg-magic-muted p-1 rounded'
  }
  return 'text-xs color-text-info color-bg-interactive-muted p-1 rounded'
})

const labelText = computed(() => (isAISuggested.value ? 'AI' : 'M'))

const tooltipText = computed(() =>
  isSuggested.value
    ? isAISuggested.value
      ? 'Suggested by AI'
      : 'Suggested by Manually'
    : 'Add keywords to suggestions'
)

const emit = defineEmits(['suggestionStatusChange'])

const changeSuggestedState = async () => {
  let toastMessage = ''
  isSuggested.value = !isSuggested.value
  try {
    const data: any = await $fetch(`/api/keywords/${suggestion.id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: { suggested: isSuggested.value }
    })

    if (isSuggested.value) {
      toastMessage = 'Keyword added to suggestions'
    } else {
      toastMessage = 'Keyword removed from suggestions'
    }
    toast({
      title: toastMessage
    })
    emit('suggestionStatusChange', suggestion, isSuggested.value)
  } catch (error) {
    isSuggested.value = !isSuggested.value
    toastMessage = 'Server error'
    toast({
      variant: 'destructive',
      title: toastMessage
    })
  }
}
</script>

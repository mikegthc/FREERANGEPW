<template>
  <div class="flex gap-2 text-center">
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
    {{ suggestion.keyword }}
  </div>
</template>

<script setup lang="ts">
import { LucideCheckCircle2, LucideListPlus } from 'lucide-vue-next'
import { useToast } from '@/components/ui/toast'

const { toast } = useToast()

const { suggestion } = defineProps(['suggestion'])

const iconComponent = computed(() => {
  if (suggestion.suggested) {
    return LucideCheckCircle2
  }
  return LucideListPlus
})

const iconSize = computed(() => (suggestion.suggested ? 25 : 20))

const iconFill = computed(() => {
  if (suggestion.ai_suggested && suggestion.suggested) {
    return '#9333EA'
  }
  if (suggestion.suggested) {
    return '#2563EB'
  }
  return undefined
})

const iconClass = computed(() => {
  if (suggestion.suggested) {
    return 'text-white cursor-pointer w-6 h-6'
  }
  return 'color-icon-disabled cursor-pointer w-6 h-6'
})

const labelClass = computed(() => {
  if (suggestion.ai_suggested) {
    return 'text-xs color-text-magic color-bg-magic-muted p-1 rounded'
  }
  return 'text-xs color-text-info color-bg-interactive-muted p-1 rounded'
})

const labelText = computed(() => (suggestion.ai_suggested ? 'AI' : 'M'))

const tooltipText = computed(() =>
  suggestion.suggested
    ? 'Remove keyword from the brief'
    : 'Add keyword to the brief'
)

const emit = defineEmits(['suggestionStatusChange'])

const changeSuggestedState = async () => {
  let toastMessage = ''
  try {
    //suggestion.suggested = !suggestion.suggested
    const data: any = await $fetch(`/api/keywords/${suggestion.id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: { suggested: suggestion.suggested }
    })

    if (!suggestion.suggested) {
      toastMessage = 'Keyword added to the brief'
    } else {
      toastMessage = 'Keyword removed from the brief'
    }
    toast({
      title: toastMessage
    })
    emit('suggestionStatusChange', suggestion, !suggestion.suggested)
  } catch (error) {
    //suggestion.suggested = !suggestion.suggested
    toastMessage = 'Server error'
    toast({
      variant: 'destructive',
      title: toastMessage
    })
  }
}
</script>

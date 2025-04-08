<template>
  <div
    class="text-center relative"
    v-if="isVisible">
    <Button
      @click="onButtonClick"
      variant="ghost"
      class="cursor-pointer text-xs color-text-muted px-1 py-1">
      Similarity
    </Button>
  </div>
</template>

<script setup lang="ts">
import { Button } from '~/components/ui/button'

const props = defineProps({
  similarity: {
    type: Number,
    default: 0
  },
  isVisible: {
    type: Boolean,
    default: true
  }
})

const emit = defineEmits(['buttonClick'])

const onButtonClick = () => {
  emit('buttonClick')
}
</script> 
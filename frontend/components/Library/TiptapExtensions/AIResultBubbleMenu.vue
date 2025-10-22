<template>
  <!-- Loader overlay -->
  <div
    v-if="!replacementResult"
    class="relative flex flex-col items-start w-[40rem] rounded-md border border-zinc-200 bg-white shadow-md py-1 px-3">
    <div class="flex p-0 items-center gap-2 self-stretch">
      <div class="relative p-2">
        <LucideSparkles
          :size="16"
          class="text-purple-600" />
        <LucideLoader2
          :size="32"
          class="absolute top-0 left-0 animate-spin color-icon opacity-30" />
      </div>
      <span class="text-sm color-text-muted">AI is thinking ...</span>
    </div>
  </div>
  <div
    class="relative flex flex-col items-start w-[22rem] rounded-md border border-zinc-200 bg-white shadow-md"
    v-else>
    <div
      class="flex p-3 flex-col justify-center items-start gap-2 border-b border-zinc-200 self-stretch text-sm">
      {{ replacementResult }}
    </div>
    <template v-if="replacementResult">
      <form
        @submit.prevent="formSubmit"
        class="flex p-3 items-center gap-2 rounded-md border-b border-zinc-200 self-stretch">
        <LucideSparkles
          :size="16"
          :stroke-width="2"
          class="shrink-0 w-4 h-4 text-purple-600" />
        <Input
          @pointerdown.stop="emit('inputFocus')"
          @focus="emit('inputFocus')"
          @blur="emit('inputFocusOut')"
          placeholder="Ask AI to edit or generate..."
          class="text-sm h-7 p-0 border-none outline-none shadow-none focus:border-none focus:outline-none focus-visible:ring-0"
          ref="inputRef"
          v-model="promptInput" />
        <Button
          class="flex shrink-0 w-7 h-7 justify-center items-center p-0 rounded-full bg-violet-800"
          :variant="'default'">
          <LucideArrowUp
            :size="16"
            :stroke-width="2"
            class="w-4 h-4" />
        </Button>
      </form>
      <div class="flex flex-col items-start self-stretch">
        <div class="flex flex-col items-start self-stretch p-1">
          <button
            class="flex p-1.5 items-center gap-2 self-stretch"
            @click="replaceText">
            <LucideCheck
              :size="16"
              :stroke-width="2"
              class="shrink-0 w-4 h-4 text-purple-600" />
            Replace selection
          </button>
          <button
            class="flex p-1.5 items-center gap-2 self-stretch"
            @click="emit('discard')">
            <LucideX
              :size="16"
              :stroke-width="2"
              class="shrink-0 w-4 h-4 text-purple-600" />
            Discard
          </button>
        </div>
        <hr class="border-t border-zinc-200 my-1 self-stretch" />
        <div class="flex flex-col items-start self-stretch p-1">
          <button
            class="flex p-1.5 items-center gap-2 self-stretch"
            @click="emit('tryagain')">
            <LucideCornerUpLeft
              :size="16"
              :stroke-width="2"
              class="shrink-0 w-4 h-4 text-purple-600" />
            Try again
          </button>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import {
  LucideArrowUp,
  LucideCheck,
  LucideCornerUpLeft,
  LucideLoader2,
  LucideSparkles,
  LucideX
} from 'lucide-vue-next'

const props = defineProps<{
  replacementResult: string
}>()

const promptInput = ref('')

const emit = defineEmits<{
  (e: 'replace', value: string): void
  (e: 'discard'): void
  (e: 'tryagain'): void
  (e: 'customPrompt', value: string): void
  (e: 'inputFocus'): void
  (e: 'inputFocusOut'): void
}>()

const replaceText = () => {
  emit('replace', props.replacementResult)
}

const formSubmit = () => {
  emit('customPrompt', promptInput.value)
  promptInput.value = ''
}
</script>

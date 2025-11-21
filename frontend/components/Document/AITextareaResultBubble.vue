<template>
  <!-- Loader overlay -->
  <div
    v-if="!replacementResult"
    class="relative flex flex-col items-start w-[40rem] rounded-md border color-border color-bg shadow-md py-1 px-3"
    @mousedown.stop
    @click.stop>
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
    v-else
    class="ai-bubble-menu relative flex flex-col items-start w-[50rem] rounded-md border color-border color-bg shadow-md max-h-[80vh] overflow-y-auto text-sm"
    @mousedown.stop
    @click.stop>
    <div class="flex flex-col gap-3 p-3">
      <div
        class="w-full bg-red-50 border border-red-200 rounded-md px-3 py-2 mb-1"
        v-if="errorMessage">
        <p
          class="text-xs text-red-600"
          v-if="errorMessage">
          {{ errorMessage }}
        </p>
      </div>
      <div>
        <VueShowdown :markdown="normalizedMarkdown" />
      </div>
      <div class="flex items-center gap-2 w-full pt-1 text-xs">
        <button
          class="flex items-center gap-1.5 px-3 py-1.5 bg-purple-600 hover:bg-purple-700 text-white rounded-md transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          @click="replaceText"
          :disabled="!replaceInputEnabled">
          <LucideCheck class="w-3.5 h-3.5 text-white" />
          Accept
        </button>
        <button
          class="flex items-center gap-1.5 px-3 py-1.5 hover:bg-accent text-foreground rounded-md transition-colors border border-border bg-white"
          @click="discardText">
          <LucideX class="w-3.5 h-3.5 text-purple-600" />
          Discard
        </button>
        <button
          class="flex items-center gap-1.5 px-3 py-1.5 hover:bg-accent text-foreground rounded-md transition-colors border border-border bg-white"
          @click="tryAgain">
          <LucideRotateCw class="w-3.5 h-3.5 text-purple-600" />
          Try again
        </button>
      </div>
    </div>

    <form
      @submit.prevent="formSubmit"
      class="flex p-3 items-center gap-2 border-t color-border self-stretch">
      <LucideSparkles
        :size="16"
        :stroke-width="2"
        class="shrink-0 w-4 h-4 text-purple-600" />
      <Input
        @pointerdown.stop="emit('inputFocus')"
        @focus="emit('inputFocus')"
        @blur="emit('inputFocusOut')"
        placeholder="Tell AI what to do next..."
        class="text-sm h-7 p-0 border-none outline-none shadow-none focus:border-none focus:outline-none focus-visible:ring-0"
        ref="inputRef"
        v-model="promptInput" />
      <Button
        class="flex shrink-0 w-7 h-7 justify-center items-center p-0 rounded-full bg-violet-800"
        :variant="'default'"
        :disabled="!promptInput || !replaceInputEnabled">
        <LucideArrowUp
          :size="16"
          :stroke-width="2"
          class="w-4 h-4" />
      </Button>
    </form>
  </div>
</template>

<script setup lang="ts">
import {
  LucideArrowUp,
  LucideCheck,
  LucideLoader2,
  LucideRotateCw,
  LucideSparkles,
  LucideX
} from 'lucide-vue-next'
import { VueShowdown } from 'vue-showdown'

const props = defineProps<{
  replacementResult: string
  errorMessage?: string
  replaceInputEnabled?: boolean
}>()

const promptInput = ref('')

const normalizedMarkdown = computed(() => {
  return props.replacementResult.replace(/\\n/g, '\n')
})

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

const discardText = () => {
  emit('discard')
}

const tryAgain = () => {
  emit('tryagain')
}

const formSubmit = () => {
  emit('customPrompt', promptInput.value)
  promptInput.value = ''
}
</script>

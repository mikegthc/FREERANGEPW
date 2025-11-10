<template>
  <!-- Loader overlay -->
  <div
    v-if="!result && (!isMultiRewrite || !parsedMultiResult)"
    class="relative flex flex-col items-start w-[40rem] rounded-md border color-border color-bg shadow-md py-1 px-3">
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
  <!-- Multi-rewrite results -->
  <div
    v-else-if="isMultiRewrite && parsedMultiResult"
    class="relative flex flex-col items-start w-[22rem] rounded-md border color-border color-bg shadow-md max-h-[80vh] overflow-y-auto">
    <div class="flex flex-col w-full">
      <div
        v-for="(replacement, index) in parsedMultiResult.replacement"
        :key="index"
        class="flex px-3 py-2 flex-col justify-center items-start gap-2 self-stretch text-sm break-all">
        <VueShowdown :markdown="normalizeMarkdownText(replacement)" />
      </div>
    </div>
    <template
      v-if="
        parsedMultiResult.replacement &&
        parsedMultiResult.replacement.length > 0
      ">
      <form
        @submit.prevent="formSubmit"
        class="flex p-3 items-center gap-2 rounded-md border-b color-border self-stretch">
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
            @click="acceptMultiText">
            <LucideCheck
              :size="16"
              :stroke-width="2"
              class="shrink-0 w-4 h-4 text-purple-600" />
            Replace all selections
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
        <hr class="border-t color-border my-1 self-stretch" />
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
  <!-- Single rewrite result -->
  <div
    v-else
    class="relative flex flex-col items-start w-[22rem] rounded-md border color-border color-bg shadow-md">
    <div
      class="flex p-3 flex-col justify-center items-start gap-2 border-b color-border self-stretch text-sm break-all">
      <VueShowdown :markdown="normalizedMarkdown" />
    </div>
    <template v-if="result">
      <form
        @submit.prevent="formSubmit"
        class="flex p-3 items-center gap-2 rounded-md border-b color-border self-stretch">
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
          :variant="'default'"
          :disabled="promptInput.length === 0">
          <LucideArrowUp
            :size="16"
            :stroke-width="2"
            class="w-4 h-4" />
        </Button>
      </form>
      <div class="flex flex-col items-start self-stretch">
        <div class="flex flex-col items-start self-stretch p-1">
          <button
            class="flex p-1.5 items-center gap-2 self-stretch disabled:opacity-50 disabled:cursor-not-allowed"
            @click="acceptText"
            :disabled="!replaceInputEnabled">
            <LucideCheck
              :size="16"
              :stroke-width="2"
              class="shrink-0 w-4 h-4 text-purple-600" />
            {{ type === 'rewrite' ? 'Replace selection' : 'Accept' }}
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
        <hr class="border-t color-border my-1 self-stretch" />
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
import { VueShowdown } from 'vue-showdown'

const props = defineProps<{
  result: string
  type: 'rewrite' | 'generate'
  isMultiRewrite?: boolean
  replaceInputEnabled?: boolean
}>()

const promptInput = ref('')

const normalizedMarkdown = computed(() => {
  return props.result.replace(/\\n/g, '\n')
})

// Parse JSON result for multi-rewrite
const parsedMultiResult = computed(() => {
  if (!props.isMultiRewrite || !props.result) return null

  try {
    const parsed = JSON.parse(props.result)
    // Check if it has the expected structure with replacement array
    if (parsed && Array.isArray(parsed.replacement)) {
      return parsed
    }
    return null
  } catch (e) {
    // If parsing fails, return null
    return null
  }
})

const normalizeMarkdownText = (text: string) => {
  return text.replace(/\\n/g, '\n')
}

const emit = defineEmits<{
  (e: 'accept'): void
  (e: 'discard'): void
  (e: 'tryagain'): void
  (e: 'customPrompt', value: string): void
  (e: 'inputFocus'): void
  (e: 'inputFocusOut'): void
}>()

const acceptText = () => {
  emit('accept')
}

const acceptMultiText = () => {
  if (
    parsedMultiResult.value &&
    Array.isArray(parsedMultiResult.value.replacement)
  ) {
    emit('accept', parsedMultiResult.value.replacement)
  }
}

const formSubmit = () => {
  emit('customPrompt', promptInput.value)
  promptInput.value = ''
}
</script>

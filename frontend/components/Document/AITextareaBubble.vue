<template>
  <div class="relative z-10">
    <!-- AI Bubble Menu -->
    <div
      v-if="showBubble"
      class="ai-bubble-menu flex flex-col gap-2 absolute"
      @mousedown="handleClickOutside"
      @click="handleClickOutside">
      <!-- AI Result Menu -->
      <DocumentAITextareaResultBubble
        v-if="showResult"
        :replacementResult="replacementResult"
        :replaceInputEnabled="replaceInputEnabled"
        :errorMessage="errorMessage"
        :resultStep="resultStep"
        :isFallback="isFallback"
        @replace="handleReplace"
        @discard="handleDiscard"
        @tryagain="handleTryAgain"
        @customPrompt="handleCustomPrompt"
        @inputFocus="emit('inputFocus')"
        @inputFocusOut="emit('inputFocusOut')" />

      <!-- AI Input Form -->
      <template v-else>
        <form
          @submit.prevent="formSubmit"
          class="flex w-[40rem] px-3 py-2 items-center gap-2 rounded-md border color-border color-bg shadow-md"
          @mousedown.stop
          @click.stop>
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
            type="submit"
            :variant="'default'"
            @click.stop>
            <LucideArrowUp
              :size="16"
              :stroke-width="2"
              class="w-4 h-4" />
          </Button>
        </form>

        <!-- Quick Actions -->
        <aside
          class="w-80 color-bg color-border border flex flex-col rounded-md shadow-md"
          @mousedown.stop
          @click.stop>
          <nav class="flex flex-col items-start self-stretch">
            <div class="text-zinc-500 text-xs p-2">
              Edit or review selection
            </div>
            <button
              class="flex p-1.5 items-center gap-2 self-stretch"
              @click.stop="rewrite({ operation: 'rewrite' })">
              <LucideSearch
                :size="16"
                class="text-purple-600" />
              Rewrite
            </button>

            <button
              class="flex p-1.5 items-center gap-2 self-stretch"
              @click.stop="rewrite({ operation: 'make it shorter' })">
              <LucideMinus
                :size="16"
                class="text-purple-600" />
              Make shorter
            </button>

            <button
              class="flex p-1.5 items-center gap-2 self-stretch"
              @click.stop="rewrite({ operation: 'make it longer' })">
              <LucidePlus
                :size="16"
                class="text-purple-600" />
              Make longer
            </button>

            <button
              class="flex p-1.5 items-center gap-2 self-stretch"
              @click.stop="rewrite({ operation: 'fix grammar' })">
              <LucideCheckCheck
                :size="16"
                class="text-purple-600" />
              Fix spelling & grammar
            </button>
          </nav>
        </aside>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  LucideArrowUp,
  LucideCheckCheck,
  LucideMinus,
  LucidePlus,
  LucideSearch,
  LucideSparkles
} from 'lucide-vue-next'

interface Props {
  showBubble: boolean
  showResult?: boolean
  replacementResult?: string
  replaceInputEnabled?: boolean
  errorMessage?: string
  resultStep?: number
  isFallback?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  showResult: false,
  replacementResult: '',
  replaceInputEnabled: false,
  errorMessage: '',
  resultStep: 0,
  isFallback: false
})

const inputRef = ref<HTMLInputElement>()
const promptInput = ref('')

const emit = defineEmits<{
  (e: 'rewrite', value: any): void
  (e: 'replace', value: string): void
  (e: 'discard'): void
  (e: 'tryagain'): void
  (e: 'customPrompt', value: string): void
  (e: 'inputFocus'): void
  (e: 'inputFocusOut'): void
  (e: 'close'): void
}>()

const rewrite = (options?: any) => {
  emit('rewrite', options)
  promptInput.value = ''
}

const handleReplace = (value: string) => {
  console.log('handleReplace', value)
  emit('replace', value)
}

const handleDiscard = () => {
  emit('discard')
}

const handleTryAgain = () => {
  emit('tryagain')
}

const handleCustomPrompt = (value: string) => {
  emit('customPrompt', value)
}

const formSubmit = () => {
  rewrite({
    prompt: promptInput.value,
    operation: 'custom'
  })
}

const handleClickOutside = () => {
  emit('close')
}
</script>

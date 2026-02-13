<template>
  <div
    v-if="!result && (!isMultiRewrite || !parsedMultiResult)"
    class="relative flex flex-col items-start w-[40rem] rounded-md border color-border color-bg shadow-xl py-1 px-3">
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
    class="relative flex flex-col items-start w-[50rem] rounded-md border color-border color-bg shadow-xl overflow-y-auto text-sm">
    <div class="flex flex-col gap-3 p-3 self-stretch">
      <div
        class="w-full bg-red-50 border border-red-200 rounded-md px-3 py-2 mb-1"
        v-if="resultStep != 3 && errorMessage">
        <p
          class="text-xs text-red-600"
          v-if="errorMessage">
          {{ errorMessage }}
        </p>
      </div>
      <div
        class="result-container-wrapper relative"
        v-if="isMultiRewrite && parsedMultiResult">
        <div
          ref="resultContainerRef"
          class="result-container flex flex-col w-full max-h-[300px] overflow-y-auto"
          @scroll="handleScroll">
          <div
            v-for="(replacement, index) in parsedMultiResult.replacement"
            :key="index"
            class="flex flex-col justify-center items-start gap-2 self-stretch text-sm break-all">
            <VueShowdown
              :markdown="normalizeMarkdownText(replacement)"
              class="result-markdown" />
          </div>
        </div>
        <div
          v-if="showTopFade"
          class="fade-top"></div>
        <div
          v-if="showBottomFade"
          class="fade-bottom"></div>
      </div>
      <div
        v-else
        class="result-container-wrapper relative">
        <div
          ref="resultContainerRef"
          class="result-container max-h-[300px] overflow-y-auto"
          @scroll="handleScroll">
          <VueShowdown
            :markdown="normalizedMarkdown"
            class="result-markdown" />
        </div>
        <div
          v-if="showTopFade"
          class="fade-top"></div>
        <div
          v-if="showBottomFade"
          class="fade-bottom"></div>
      </div>
      <div
        v-if="resultStep && resultStep > 0"
        class="flex items-center gap-2 w-full cursor-pointer hover:opacity-80 transition-opacity">
        <template v-if="resultStep === 1">
          <LucideLoader2 class="w-3.5 h-3.5 animate-spin shrink-0" />
          <span class="text-xs text-muted-foreground">
            Step 1/2 Generating text...
          </span>
        </template>
        <template v-if="resultStep === 2">
          <LucideLoader2 class="w-3.5 h-3.5 animate-spin shrink-0" />
          <span class="text-xs text-muted-foreground">
            Step 2/2 Validation...
          </span>
        </template>
        <template v-if="resultStep === 3">
          <Accordion
            type="single"
            collapsible
            class="w-full border-0 p-0">
            <AccordionItem
              value="validation-failed"
              class="border-0 p-0">
              <AccordionTrigger
                class="flex justify-start items-center gap-2 w-full border-0 p-0 cursor-pointer hover:opacity-80 transition-opacity">
                <LucideTriangleAlert
                  class="w-3.5 h-3.5 text-orange-600 shrink-0" />
                <span class="text-xs text-muted-foreground">
                  Step 2/2 Validation failed.
                </span>
              </AccordionTrigger>
              <AccordionContent class="border-0 p-0 pt-4">
                <div class="w-full pl-6 max-h-[120px] overflow-y-auto">
                  <p class="text-xs text-muted-foreground">
                    {{ errorMessage }}
                  </p>
                </div>
              </AccordionContent>
            </AccordionItem>
          </Accordion>
        </template>
      </div>
      <div class="flex items-center gap-2 w-full pt-1 text-xs">
        <button
          class="flex items-center gap-1.5 px-3 py-1.5 bg-purple-600 hover:bg-purple-700 text-white rounded-md transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
          @click="acceptText"
          :disabled="!replaceInputEnabled">
          <LucideCheck class="w-3.5 h-3.5 text-white" />
          {{ isFallback ? 'Accept Anyway' : 'Accept' }}
        </button>
        <button
          class="flex items-center gap-1.5 px-3 py-1.5 hover:bg-accent text-foreground rounded-md transition-colors border border-border bg-white disabled:opacity-50 disabled:cursor-not-allowed"
          @click="emit('discard')"
          aria-label="Discard">
          <LucideX class="w-3.5 h-3.5 text-purple-600" />
          Discard
        </button>
        <button
          class="flex items-center gap-1.5 px-3 py-1.5 hover:bg-accent text-foreground rounded-md transition-colors border border-border bg-white disabled:opacity-50 disabled:cursor-not-allowed"
          @click="emit('tryagain')"
          :disabled="!replaceInputEnabled">
          <LucideRotateCw class="w-3.5 h-3.5 text-purple-600" />
          Try again
        </button>
      </div>
    </div>

    <form
      @submit.prevent="formSubmit"
      class="flex p-3 items-center gap-2 border-t color-border self-stretch"
      ref="formContainerRef">
      <LucideSparkles
        :size="16"
        :stroke-width="2"
        class="shrink-0 w-4 h-4 text-purple-600" />
      <Input
        :disabled="!replaceInputEnabled"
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
  LucideTriangleAlert,
  LucideX
} from 'lucide-vue-next'
import { VueShowdown } from 'vue-showdown'

const props = defineProps<{
  result: string
  type: 'rewrite' | 'generate'
  isMultiRewrite?: boolean
  replaceInputEnabled?: boolean
  errorMessage?: string
  isFallback?: boolean
  resultStep?: number
}>()

const promptInput = ref('')
const resultContainerRef = ref<HTMLElement | null>(null)
const formContainerRef = ref<HTMLElement | null>(null)
const showTopFade = ref(false)
const showBottomFade = ref(false)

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

const formSubmit = () => {
  emit('customPrompt', promptInput.value)
  promptInput.value = ''
}

const checkScrollState = () => {
  if (!resultContainerRef.value) {
    showTopFade.value = false
    showBottomFade.value = false
    return
  }

  const container = resultContainerRef.value
  const { scrollTop, scrollHeight, clientHeight } = container

  // Check if content is scrollable
  const isScrollable = scrollHeight > clientHeight

  if (!isScrollable) {
    showTopFade.value = false
    showBottomFade.value = false
    return
  }

  // Show top fade if scrolled down
  showTopFade.value = scrollTop > 0

  // Show bottom fade if not at bottom (with small threshold for rounding)
  const isAtBottom = scrollTop + clientHeight >= scrollHeight - 1
  showBottomFade.value = !isAtBottom
}

const handleScroll = () => {
  checkScrollState()
}

onMounted(() => {
  document.addEventListener('selectionchange', handleSelectionChange)

  const container = resultContainerRef.value
  if (!container) return

  // Check scroll state initially and after content loads
  checkScrollState()

  // Use nextTick to ensure content is rendered
  nextTick(() => {
    checkScrollState()

    // Also check on resize
    const resizeObserver = new ResizeObserver(() => {
      checkScrollState()
    })
    resizeObserver.observe(container)

    // Cleanup on unmount
    onUnmounted(() => {
      resizeObserver.disconnect()
    })
  })
})

// Watch for result changes to update scroll state
watch([() => props.result, () => props.isMultiRewrite], () => {
  nextTick(() => {
    checkScrollState()
  })

  //document.addEventListener('selectstart', handleSelectStart, true)
})

const handleSelectionChange = () => {
  const container = resultContainerRef.value
  const formContainer = formContainerRef.value
  if (!container) return
  const sel = window.getSelection()
  if (!sel || sel.rangeCount === 0) return

  const range = sel.getRangeAt(0)

  // If the selection is happening inside the form (input, button, etc.),
  // don't touch it so the input stays fully focusable/usable.
  if (
    formContainer &&
    (formContainer.contains(range.startContainer) ||
      formContainer.contains(range.endContainer))
  ) {
    return
  }

  // If selection starts outside container
  if (!container.contains(range.startContainer)) {
    sel.removeAllRanges()
    const newRange = document.createRange()
    newRange.setStart(container, 0)
    newRange.collapse(true)
    sel.addRange(newRange)
    return
  }

  // If selection ends outside container
  if (!container.contains(range.endContainer)) {
    const newRange = document.createRange()
    newRange.setStart(range.startContainer, range.startOffset)
    newRange.setEnd(container, container.childNodes.length)
    sel.removeAllRanges()
    sel.addRange(newRange)
  }
}

onUnmounted(() => {
  document.removeEventListener('selectionchange', handleSelectionChange)
})
</script>

<style scoped>
.result-container-wrapper {
  width: 100%;
}

.fade-top,
.fade-bottom {
  position: absolute;
  left: 0;
  right: 0;
  height: 24px;
  pointer-events: none;
  z-index: 10;
}

.fade-top {
  top: 0;
  background: linear-gradient(
    to bottom,
    hsl(var(--background)) 0%,
    transparent 100%
  );
}

.fade-bottom {
  bottom: 0;
  background: linear-gradient(
    to top,
    hsl(var(--background)) 0%,
    transparent 100%
  );
}
</style>

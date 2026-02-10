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
          class="w-80 color-bg color-border border flex flex-col rounded-md shadow-md text-sm"
          @mousedown.stop
          @click.stop>
          <nav class="flex flex-col items-start self-stretch relative p-1">
            <div class="text-zinc-500 text-xs p-2">
              Edit or review selection
            </div>
            <button
              class="flex p-1.5 items-center gap-2 self-stretch"
              @click.stop="rewrite({ operation: 'rewrite' })">
              <LucideRefreshCcw
                :size="16"
                class="text-purple-600" />
              Rewrite
            </button>

            <div
              class="group self-stretch"
              @mouseenter="handleMenuEnter('item1')"
              @mouseleave="handleMenuLeave('item1')">
              <div
                class="flex p-1.5 items-center gap-2 self-stretch cursor-pointer">
                <LucideRefreshCcwDot
                  :size="16"
                  class="text-purple-600" />
                Rewrite & include keywords
                <LucideChevronRight
                  :size="16"
                  class="ml-auto" />
              </div>

              <!-- Flyout -->
              <div
                class="absolute left-[calc(100%-0.5rem)] top-0 pl-3 pointer-events-auto"
                @mouseenter="handleMenuEnter('item1')">
                <div
                  v-show="activeMenuKey === 'item1'"
                  class="w-[296px] rounded-md color-bg shadow-xl border">
                  <div class="p-2 border-b">
                    <div class="relative">
                      <LucideSearch
                        :size="14"
                        :stroke-width="2"
                        class="absolute left-2 top-1/2 -translate-y-1/2 text-zinc-400" />
                      <Input
                        v-model="searchQuery"
                        placeholder="Search keywords..."
                        class="h-8 text-xs pl-7 pr-2 py-1"
                        @pointerdown.stop="emit('inputFocus')"
                        @focus="emit('inputFocus')"
                        @blur="emit('inputFocusOut')" />
                    </div>
                  </div>
                  <div
                    class="overflow-y-auto overflow-x-hidden visiblescrollbar max-h-80"
                    v-if="filteredCheckboxItems.length > 0">
                    <div
                      v-if="computedCheckboxItems.length > 0"
                      class="p-2">
                      <ul
                        class=""
                        v-if="filteredCheckboxItems.length > 0">
                        <li
                          v-for="item in filteredCheckboxItems"
                          :key="item.id"
                          class="flex gap-2 px-2 rounded hover:bg-slate-100 items-center">
                          <Checkbox
                            :id="`checkbox_${item.id}`"
                            :checked="selectedCheckboxes.includes(item.label)"
                            @update:modelValue="
                              (val) => toggleCheckbox(item.label, !!val)
                            " />
                          <label
                            :for="`checkbox_${item.id}`"
                            class="flex flex-1 items-center min-h-8 py-1 text-sm leading-none peer-disabled:cursor-not-allowed peer-disabled:opacity-70">
                            {{ item.label }}
                          </label>
                        </li>
                      </ul>
                      <div
                        v-else
                        class="text-xs color-text-muted text-center py-4">
                        No keywords found
                      </div>
                    </div>
                  </div>
                  <div
                    v-else
                    class="text-xs color-text-muted text-center py-4">
                    No keywords found
                  </div>
                  <hr />
                  <div
                    class="p-2"
                    v-show="selectedCheckboxes.length > 0">
                    <button
                      class="w-full flex items-center justify-center gap-2 px-4 py-2 bg-purple-600 hover:bg-purple-700 disabled:opacity-50 disabled:cursor-not-allowed text-white text-sm rounded-md transition-colors"
                      @click="rewriteWithKeywords">
                      Rewrite with selected keywords
                      <LucideArrowRight
                        :size="16"
                        :stroke-width="1" />
                    </button>
                  </div>
                </div>
              </div>
            </div>

            <button
              class="flex p-1.5 items-center gap-2 self-stretch"
              @click.stop="rewrite({ operation: 'make it shorter' })">
              <LucideEqual
                :size="16"
                class="text-purple-600" />
              Make shorter
            </button>

            <button
              class="flex p-1.5 items-center gap-2 self-stretch"
              @click.stop="rewrite({ operation: 'make it longer' })">
              <LucideMenu
                :size="16"
                class="text-purple-600" />
              Make longer
            </button>

            <div
              class="group self-stretch"
              @mouseenter="handleMenuEnter('item2')"
              @mouseleave="handleMenuLeave('item2')">
              <div
                class="flex p-1.5 items-center gap-2 self-stretch cursor-pointer">
                <LucideMic
                  :size="16"
                  class="text-purple-600" />
                Change Tone
                <LucideChevronRight
                  :size="16"
                  class="ml-auto" />
              </div>

              <!-- Flyout -->
              <div
                class="absolute left-[calc(100%-0.5rem)] top-0 pl-3 pointer-events-auto"
                @mouseenter="handleMenuEnter('item2')">
                <div
                  v-show="activeMenuKey === 'item2'"
                  class="w-[17rem] rounded-md color-bg shadow-xl border">
                  <ul class="p-2 overflow-y-auto visiblescrollbar">
                    <li
                      v-for="tone in tones"
                      :key="tone"
                      class="flex">
                      <button
                        class="flex rounded hover:bg-slate-100 items-center justify-start p-2 w-full gap-2"
                        @click="changeTone(tone)">
                        <LucideMic
                          :size="16"
                          class="text-purple-600" />
                        {{ tone }}
                      </button>
                    </li>
                  </ul>
                </div>
              </div>
            </div>
          </nav>
        </aside>
      </template>
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  LucideArrowRight,
  LucideArrowUp,
  LucideCheckCheck,
  LucideChevronRight,
  LucideEqual,
  LucideMenu,
  LucideMic,
  LucideMinus,
  LucidePlus,
  LucideRefreshCcw,
  LucideRefreshCcwDot,
  LucideSearch,
  LucideSparkles
} from 'lucide-vue-next'
import { useContentStore } from '~/store/content'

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

watch(
  () => props.showBubble,
  (newVal) => {
    if (newVal) {
      selectedCheckboxes.value = []
      promptInput.value = ''
      activeMenuKey.value = null
      searchQuery.value = ''
    }
  }
)

const contentStore = useContentStore()

const inputRef = ref<HTMLInputElement>()
const promptInput = ref('')

const tones = [
  'Authoritative',
  'Empathetic',
  'Informative',
  'Informal',
  'Inspirational',
  'Formal',
  'Friendly',
  'Persuasive',
  'Promotional'
]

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

const rewriteWithKeywords = () => {
  rewrite({
    operation: 'rewrite with keywords',
    keywords: selectedCheckboxes.value
  })
}

const changeTone = (tone: string) => {
  rewrite({
    operation: `change tone to ${tone.toLocaleLowerCase()}`
  })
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

const activeMenuKey = ref<string | null>(null)
let activeMenuCloseTimer: number | null = null

const handleMenuEnter = (key: string) => {
  // Cancel any pending close and immediately show this menu
  if (activeMenuCloseTimer !== null) {
    clearTimeout(activeMenuCloseTimer)
    activeMenuCloseTimer = null
  }
  activeMenuKey.value = key
}

const handleMenuLeave = (key: string, delay = 300) => {
  // Increased delay to allow smooth transition between trigger and flyout
  // Only close if we're still on the same menu key (hasn't changed to another)
  if (activeMenuCloseTimer !== null) {
    clearTimeout(activeMenuCloseTimer)
  }
  activeMenuCloseTimer = window.setTimeout(() => {
    // Only close if this is still the active menu (hasn't been changed by mouseenter)
    if (activeMenuKey.value === key) {
      activeMenuKey.value = null
    }
    activeMenuCloseTimer = null
  }, delay)
}

const searchQuery = ref('')

const computedCheckboxItems = computed(
  () =>
    contentStore.keywordsAnalysis?.keyword_suggestions.data
      .filter((item) => item.suggested)
      .map((item) => {
        return { label: item.keyword, id: item.id }
      }) || []
)

const filteredCheckboxItems = computed(() => {
  const items = computedCheckboxItems.value || []
  const q = searchQuery.value.trim().toLowerCase()
  if (!q) return items
  return items.filter((it: any) => it.label.toLowerCase().includes(q))
})

const selectedCheckboxes = ref<string[]>([])

const toggleCheckbox = (keyword: string, checked: boolean) => {
  if (checked) {
    if (!selectedCheckboxes.value.includes(keyword)) {
      selectedCheckboxes.value.push(keyword)
    }
  } else {
    selectedCheckboxes.value = selectedCheckboxes.value.filter(
      (x) => x !== keyword
    )
  }
}
</script>

<template>
  <div
    class="relative w-full"
    @click="handleClickOutside"
    @mousedown="handleClickOutside">
    <div class="space-y-1">
      <form
        @submit.prevent="formSubmit"
        class="flex w-[40rem] px-3 py-2 items-center gap-2 rounded-md border color-border color-bg shadow-xl"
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
          class="text-sm h-7 p-0 border-none outline-none shadow-none focus:border-none focus:outline-none focus-visible:ring-0 ai-input-field"
          ref="inputRef"
          v-model="promptInput" />
        <Button
          class="flex shrink-0 w-7 h-7 justify-center items-center p-0 rounded-full bg-violet-800"
          type="submit"
          :variant="'default'">
          <LucideArrowUp
            :size="16"
            :stroke-width="2"
            class="w-4 h-4" />
        </Button>
      </form>

      <aside
        class="w-80 color-bg color-border border flex flex-col rounded-md relative shadow-xl"
        @mousedown.stop
        @click.stop>
        <div class="text-zinc-500 text-xs p-2">Edit or review selection</div>
        <nav class="flex flex-col text-sm p-1">
          <button
            class="flex p-1.5 items-center gap-2 self-stretch hover:bg-accent cursor-pointer"
            type="button"
            @click="rewrite({ operation: 'rewrite' })">
            <LucideRefreshCcw
              :size="16"
              class="text-purple-600" />
            Rewrite
          </button>
          <div
            ref="group1Ref"
            class="group"
            @mouseenter="handleMenuEnter('item1')"
            @mouseleave="handleMenuLeave('item1')">
            <div
              class="flex p-1.5 items-center gap-2 self-stretch hover:bg-accent cursor-pointer">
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
              class="absolute left-[calc(100%-0.5rem)] pl-3 pointer-events-auto"
              :style="flyout1Style"
              @mouseenter="handleMenuEnter('item1')">
              <div
                ref="flyout1ContentRef"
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
                  class="overflow-y-auto overflow-x-hidden visiblescrollbar max-h-60"
                  v-if="
                    filteredCheckboxItems.length > 0 ||
                    filteredSuggestedCheckboxItems.length > 0
                  ">
                  <div
                    v-if="computedCheckboxItemsSuggested.length > 0"
                    class="border-b p-2">
                    <div class="text-xs text-zinc-500">
                      Suggested keywords for this headline
                    </div>
                    <ul
                      class=""
                      v-if="filteredSuggestedCheckboxItems.length > 0">
                      <li
                        v-for="item in filteredSuggestedCheckboxItems"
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
                  <div
                    v-if="computedCheckboxItems.length > 0"
                    class="p-2">
                    <div
                      class="text-xs text-zinc-500"
                      v-if="computedCheckboxItemsSuggested.length > 0">
                      Other keywords
                    </div>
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
                    <span>Rewrite with selected keywords</span>
                    <LucideChevronRight
                      :size="16"
                      :stroke-width="1" />
                  </button>
                </div>
              </div>
            </div>
          </div>

          <button
            class="flex p-1.5 items-center gap-2 self-stretch hover:bg-accent cursor-pointer"
            @click="rewrite({ operation: 'make it shorter' })">
            <LucideEqual
              :size="16"
              class="text-purple-600" />
            Make shorter
          </button>

          <button
            class="flex p-1.5 items-center gap-2 self-stretch hover:bg-accent cursor-pointer"
            @click="rewrite({ operation: 'make it longer' })">
            <LucideMenu
              :size="16"
              class="text-purple-600" />
            Make longer
          </button>

          <button
            class="hidden p-1.5 items-center gap-2 self-stretch hover:bg-accent cursor-pointer"
            @click="rewrite({ operation: 'fix grammar' })">
            <LucideCheckCheck
              :size="16"
              class="text-purple-600" />
            Fix spelling & grammer
          </button>

          <div
            ref="group2Ref"
            class="group"
            @mouseenter="handleMenuEnter('item2')"
            @mouseleave="handleMenuLeave('item2')">
            <div
              class="flex p-1.5 items-center gap-2 self-stretch hover:bg-accent cursor-pointer">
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
              class="absolute left-[calc(100%-0.5rem)] pl-3 pointer-events-auto"
              :style="flyout2Style"
              @mouseenter="handleMenuEnter('item2')">
              <div
                ref="flyout2ContentRef"
                v-show="activeMenuKey === 'item2'"
                class="w-[296px] rounded-md color-bg shadow-xl border">
                <ul class="p-2 overflow-y-auto visiblescrollbar">
                  <li
                    v-for="tone in tones"
                    :key="tone"
                    class="flex">
                    <button
                      class="flex rounded hover:bg-accent cursor-pointer items-center justify-start p-2 w-full gap-2"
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

        <div class="text-zinc-500 text-xs p-2 hidden">Use AI to do more</div>

        <button class="hidden p-1.5 items-center gap-2 self-stretch">
          <LucidePlay
            :size="16"
            class="text-purple-600" />
          Continue writing...
        </button>
      </aside>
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
  LucidePlay,
  LucideRefreshCcw,
  LucideRefreshCcwDot,
  LucideSearch,
  LucideSparkles
} from 'lucide-vue-next'
import { useContentStore } from '~/store/content'

const { topNode } = defineProps<{ topNode: any }>()

const inputRef = ref<any>(null)
const group1Ref = ref<HTMLElement | null>(null)
const group2Ref = ref<HTMLElement | null>(null)
const flyout1ContentRef = ref<HTMLElement | null>(null)
const flyout2ContentRef = ref<HTMLElement | null>(null)

// Single source of truth for which flyout menu is open
const activeMenuKey = ref<string | null>(null)

// Dynamic flyout position: top-0 when fits, else align bottom with left menu
const flyout1Style = ref<Record<string, string>>({ top: '0' })
const flyout2Style = ref<Record<string, string>>({ top: '0' })

const VIEWPORT_PADDING = 8

function computeFlyoutStyle(
  groupEl: HTMLElement | null,
  flyoutContentEl: HTMLElement | null
): Record<string, string> {
  console.log('computeFlyoutStyle', groupEl, flyoutContentEl)
  if (!groupEl) return { top: '0' }
  const flyoutHeight = flyoutContentEl?.offsetHeight ?? 320
  const groupRect = groupEl.getBoundingClientRect()

  const viewportBottom = window.innerHeight - VIEWPORT_PADDING
  const wouldOverflow = groupRect.top + flyoutHeight > viewportBottom
  console.log('wouldOverflow', wouldOverflow)
  if (wouldOverflow) {
    return { top: 'auto', bottom: '0' }
  }
  return { top: '0' }
}

function updateFlyoutPosition(key: string) {
  nextTick(() => {
    if (key === 'item1') {
      flyout1Style.value = computeFlyoutStyle(
        group1Ref.value,
        flyout1ContentRef.value
      )
    } else if (key === 'item2') {
      flyout2Style.value = computeFlyoutStyle(
        group2Ref.value,
        flyout2ContentRef.value
      )
    }
  })
}
let activeMenuCloseTimer: number | null = null

const contentStore = useContentStore()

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

const computedCheckboxItemsSuggested = computed(() => {
  if (topNode.attrs.target_id) {
    return (
      contentStore.keywordsAnalysis?.keyword_placement_suggestions
        .find((item) => {
          return (
            item.heading_id.toString() === topNode.attrs.target_id.toString()
          )
        })
        ?.suggestions.map((item) => {
          return { label: item.suggestion, id: item.keyword_id }
        }) ?? []
    )
  } else {
    return []
  }
})

const computedCheckboxItems = computed(() => {
  const allItems =
    contentStore.keywordsAnalysis?.keyword_suggestions.data.map((item) => {
      return { label: item.keyword, id: item.id }
    }) || []

  // Get suggested items to exclude
  const suggestedItems = computedCheckboxItemsSuggested.value || []
  const suggestedLabels = new Set(suggestedItems.map((item) => item.label))
  const suggestedIds = new Set(suggestedItems.map((item) => item.id))

  // Filter out items that are in the suggested list
  return allItems.filter(
    (item) => !suggestedLabels.has(item.label) && !suggestedIds.has(item.id)
  )
})

const searchQuery = ref('')

const filteredSuggestedCheckboxItems = computed(() => {
  const items = computedCheckboxItemsSuggested.value || []
  const q = searchQuery.value.trim().toLowerCase()
  if (!q) return items
  return items.filter((it: any) => it.label.toLowerCase().includes(q))
})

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

const handleMenuEnter = (key: string) => {
  // Cancel any pending close and immediately show this menu
  if (activeMenuCloseTimer !== null) {
    clearTimeout(activeMenuCloseTimer)
    activeMenuCloseTimer = null
  }
  activeMenuKey.value = key
  updateFlyoutPosition(key)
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

const promptInput = ref('')
const emit = defineEmits<{
  (e: 'rewrite', value: string): void
  (e: 'inputFocus'): void
  (e: 'inputFocusOut'): void
  (e: 'close'): void
}>()

// Expose focus method to parent
const focusInput = () => {
  nextTick(() => {
    // The Input component now exposes a focus method
    if (inputRef.value && typeof (inputRef.value as any).focus === 'function') {
      ;(inputRef.value as any).focus()
    }
  })
}

defineExpose({
  focusInput
})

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

const rewrite = (options?: any) => {
  emit('rewrite', options)
  promptInput.value = ''
}

const formSubmit = () => {
  rewrite({
    prompt: promptInput.value,
    operation: 'custom'
  })
}

const handleClickOutside = () => {
  activeMenuKey.value = null
  emit('close')
}

watch(activeMenuKey, (key) => {
  if (key) updateFlyoutPosition(key)
})

onMounted(() => {
  // Test focus after a small delay
  setTimeout(() => {
    focusInput()
  }, 100)
})

onUnmounted(() => {
  // Clean up any pending timer
  if (activeMenuCloseTimer !== null) {
    clearTimeout(activeMenuCloseTimer)
    activeMenuCloseTimer = null
  }
})
</script>

<template>
  <div
    class="relative w-full"
    @click="handleClickOutside"
    @mousedown="handleClickOutside">
    <div class="space-y-2">
      <form
        @submit.prevent="formSubmit"
        class="flex w-[40rem] px-3 py-2 items-center gap-2 rounded-md border color-border color-bg"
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
        class="w-80 color-bg color-border border flex flex-col rounded-md"
        @mousedown.stop
        @click.stop>
        <div class="text-zinc-500 text-xs p-2">Edit or review selection</div>
        <nav class="flex flex-col text-sm">
          <button
            class="flex p-1.5 items-center gap-2 self-stretch"
            type="button"
            @click="rewrite({ operation: 'rewrite' })">
            <LucideRefreshCcw
              :size="16"
              class="text-purple-600" />
            Rewrite
          </button>
          <div
            class="relative group"
            @mouseenter="open('item1')"
            @mouseleave="close('item1')">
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
              class="absolute left-full -top-40 pl-2"
              @mouseenter="open('item1')"
              @mouseleave="close('item1')">
              <div
                v-show="openMenu.item1"
                class="w-[17rem] rounded-md color-bg shadow-md border">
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
                          class="flex items-center min-h-8 text-sm font-medium leading-none peer-disabled:cursor-not-allowed peer-disabled:opacity-70">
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
                    <div class="text-xs text-zinc-500">Other keywords</div>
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
                          class="flex items-center min-h-8 py-1 text-sm font-medium leading-none peer-disabled:cursor-not-allowed peer-disabled:opacity-70">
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
                    class="flex items-center justify-between h-11 py-2 px-4 shadow rounded-md text-white bg-purple-600 w-full"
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
            @click="rewrite({ operation: 'make it shorter' })">
            <LucideEqual
              :size="16"
              class="text-purple-600" />
            Make shorter
          </button>

          <button
            class="flex p-1.5 items-center gap-2 self-stretch"
            @click="rewrite({ operation: 'make it longer' })">
            <LucideMenu
              :size="16"
              class="text-purple-600" />
            Make longer
          </button>

          <button
            class="hidden p-1.5 items-center gap-2 self-stretch"
            @click="rewrite({ operation: 'fix grammar' })">
            <LucideCheckCheck
              :size="16"
              class="text-purple-600" />
            Fix spelling & grammer
          </button>

          <div
            class="relative group"
            @mouseenter="open('item2')"
            @mouseleave="close('item2')">
            <div
              class="flex p-1.5 items-center gap-2 self-stretch cursor-pointer">
              <LucideRefreshCcwDot
                :size="16"
                class="text-purple-600" />
              Change Tone
              <LucideChevronRight
                :size="16"
                class="ml-auto" />
            </div>

            <!-- Flyout -->
            <div
              class="absolute left-full -top-16 pl-2"
              @mouseenter="open('item2')"
              @mouseleave="close('item2')">
              <div
                v-show="openMenu.item2"
                class="w-[17rem] rounded-md color-bg shadow-md border">
                <ul class="p-2 overflow-y-auto visiblescrollbar">
                  <li
                    class="flex gap-2 px-2 rounded hover:bg-slate-100 items-center">
                    <button
                      class="flex items-center justify-between py-2 px-4 w-full"
                      @click="changeTone('Authoritative')">
                      Authoritative
                    </button>
                  </li>
                  <li
                    class="flex gap-2 px-2 rounded hover:bg-slate-100 items-center">
                    <button
                      class="flex items-center justify-between py-2 px-4 w-full"
                      @click="changeTone('Empathetic')">
                      Empathetic
                    </button>
                  </li>
                  <li
                    class="flex gap-2 px-2 rounded hover:bg-slate-100 items-center">
                    <button
                      class="flex items-center justify-between py-2 px-4 w-full"
                      @click="changeTone('Informative')">
                      Informative
                    </button>
                  </li>
                  <li
                    class="flex gap-2 px-2 rounded hover:bg-slate-100 items-center">
                    <button
                      class="flex items-center justify-between py-2 px-4 w-full"
                      @click="changeTone('Informal')">
                      Informal
                    </button>
                  </li>
                  <li
                    class="flex gap-2 px-2 rounded hover:bg-slate-100 items-center">
                    <button
                      class="flex items-center justify-between py-2 px-4 w-full"
                      @click="changeTone('Inspirational')">
                      Inspirational
                    </button>
                  </li>
                  <li
                    class="flex gap-2 px-2 rounded hover:bg-slate-100 items-center">
                    <button
                      class="flex items-center justify-between py-2 px-4 w-full"
                      @click="changeTone('Formal')">
                      Formal
                    </button>
                  </li>
                  <li
                    class="flex gap-2 px-2 rounded hover:bg-slate-100 items-center">
                    <button
                      class="flex items-center justify-between py-2 px-4 w-full"
                      @click="changeTone('Friendly')">
                      Friendly
                    </button>
                  </li>
                  <li
                    class="flex gap-2 px-2 rounded hover:bg-slate-100 items-center">
                    <button
                      class="flex items-center justify-between py-2 px-4 w-full"
                      @click="changeTone('Persuasive')">
                      Persuasive
                    </button>
                  </li>
                  <li
                    class="flex gap-2 px-2 rounded hover:bg-slate-100 items-center">
                    <button
                      class="flex items-center justify-between py-2 px-4 w-full"
                      @click="changeTone('Promotional')">
                      Promotional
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
import { ref, nextTick, onMounted, onUnmounted } from 'vue'
import {
  LucideArrowRight,
  LucideArrowUp,
  LucideCheckCheck,
  LucideChevronRight,
  LucideEqual,
  LucideMenu,
  LucidePlay,
  LucideRefreshCcw,
  LucideRefreshCcwDot,
  LucideSearch,
  LucideSparkles
} from 'lucide-vue-next'
import { useContentStore } from '~/store/content'

const { topNode } = defineProps<{ topNode: any }>()

const inputRef = ref<any>(null)

const openMenu = ref<{ [key: string]: boolean }>({})
const closeTimers = ref<{ [key: string]: number }>({})

const { keywordsAnalysis } = useContentStore()

const computedCheckboxItemsSuggested = computed(() => {
  if (topNode.attrs.target_id) {
    return (
      keywordsAnalysis?.keyword_placement_suggestions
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
    keywordsAnalysis?.keyword_suggestions.data.map((item) => {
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
  console.log(topNode)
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

const open = (key: string) => {
  // Clear any existing close timer when mouse re-enters
  if (closeTimers.value[key]) {
    clearTimeout(closeTimers.value[key])
    delete closeTimers.value[key]
  }
  openMenu.value[key] = true
}

const close = (key: string, delay = 200) => {
  // Clear any existing timer first
  if (closeTimers.value[key]) {
    clearTimeout(closeTimers.value[key])
  }
  closeTimers.value[key] = window.setTimeout(() => {
    openMenu.value[key] = false
    delete closeTimers.value[key]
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
  emit('close')
}

onMounted(() => {
  // Test focus after a small delay
  setTimeout(() => {
    focusInput()
  }, 100)
})

onUnmounted(() => {
  // Clean up any pending timers
  Object.values(closeTimers.value).forEach((timer) => {
    if (timer) clearTimeout(timer)
  })
  closeTimers.value = {}
})
</script>

<template>
  <div
    class="relative w-full"
    @click="handleClickOutside"
    @mousedown="handleClickOutside">
    <div class="space-y-2">
      <form
        @submit.prevent="formSubmit"
        class="flex w-[40rem] px-3 py-2 items-center gap-2 rounded-md border color-border color-bg bubble-menu"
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
        <div class="text-zinc-500 text-xs p-2 self-stretch">
          Use AI to do more
        </div>
        <nav class="flex flex-col text-sm self-stretch">
          <button
            class="flex p-1.5 items-center gap-2 self-stretch hover:bg-accent cursor-pointer"
            type="button"
            @click="generate({ operation: 'continue writing' })">
            <LucidePencil
              :size="16"
              class="color-icon-interactive" />
            Continue writing
          </button>
          <button
            class="flex p-1.5 items-center gap-2 self-stretch hover:bg-accent cursor-pointer"
            type="button"
            @click="generate({ operation: 'generate summary' })">
            <LucidePencil
              :size="16"
              class="color-icon-interactive" />
            TLDR
          </button>
          <button
            class="flex p-1.5 items-center gap-2 self-stretch hover:bg-accent cursor-pointer"
            type="button"
            @click="generate({ operation: 'generate heading for section' })">
            <LucidePencil
              :size="16"
              class="color-icon-interactive" />
            Heading for Section
          </button>
          <button
            class="flex p-1.5 items-center gap-2 self-stretch hover:bg-accent cursor-pointer"
            type="button"
            @click="generate({ operation: 'generate faq' })">
            <LucidePencil
              :size="16"
              class="color-icon-interactive" />
            Generate FAQ
          </button>
        </nav>
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { LucideArrowUp, LucidePencil, LucideSparkles } from 'lucide-vue-next'

const inputRef = ref<HTMLInputElement>()

const openMenu = ref<{ [key: string]: boolean }>({})
const closeTimers = ref<{ [key: string]: number }>({})

const promptInput = ref('')
const emit = defineEmits<{
  (e: 'generate', value: string): void
  (e: 'inputFocus'): void
  (e: 'inputFocusOut'): void
  (e: 'close'): void
}>()

const generate = (options?: any) => {
  emit('generate', options)
  promptInput.value = ''
}

const formSubmit = () => {
  generate({
    prompt: promptInput.value,
    operation: 'custom'
  })
}

const handleClickOutside = () => {
  emit('close')
}
</script>

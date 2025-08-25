<template>
  <div class="space-y-2">
    <div
      class="flex w-[40rem] px-3 py-2 items-center gap-2 rounded-md border border-zinc-200 bg-white">
      <LucideSparkles
        :size="16"
        :stroke-width="2"
        class="shrink-0 w-4 h-4 text-purple-600" />
      <Input
        placeholder="Ask AI to edit or generate..."
        class="text-sm h-4 border-none outline-none shadow-none focus:border-none focus:outline-none focus-visible:ring-0"
        ref="inputRef" />
      <Button
        class="flex shrink-0 w-7 h-7 justify-center items-center p-0 rounded-full bg-violet-800"
        :variant="'default'">
        <LucideArrowUp
          :size="16"
          :stroke-width="2"
          class="w-4 h-4" />
      </Button>
    </div>

    <aside
      class="w-80 bg-white border-zinc-200 border flex flex-col rounded-md">
      <div class="text-zinc-500 text-xs p-2">Edit or review selection</div>
      <nav class="flex flex-col text-sm">
        <button class="flex p-1.5 items-center gap-2 self-stretch">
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
          <div class="absolute left-full top-0 pl-2">
            <div
              v-show="openMenu.item1"
              class="w-[17rem] rounded-md bg-white shadow-md">
              <ul class="p-2">
                <li
                  class="flex gap-2 px-2 rounded hover:bg-slate-100 items-center">
                  <Checkbox id="terms1" />
                  <label
                    for="terms1"
                    class="flex items-center h-8 text-sm font-medium leading-none peer-disabled:cursor-not-allowed peer-disabled:opacity-70">
                    kfz versicherung e auto
                  </label>
                </li>
                <li
                  class="flex gap-2 px-2 rounded hover:bg-slate-100 items-center">
                  <Checkbox id="terms2" />
                  <label
                    for="terms2"
                    class="flex items-center h-8 text-sm font-medium leading-none peer-disabled:cursor-not-allowed peer-disabled:opacity-70">
                    e auto versicherung kosten
                  </label>
                </li>
                <li
                  class="flex gap-2 px-2 rounded hover:bg-slate-100 items-center">
                  <Checkbox id="terms3" />
                  <label
                    for="terms3"
                    class="flex items-center h-8 text-sm font-medium leading-none peer-disabled:cursor-not-allowed peer-disabled:opacity-70">
                    elektroauto-ver­sicherung
                  </label>
                </li>
              </ul>
              <hr />
              <div class="p-2">
                <button
                  class="flex items-center justify-between h-11 py-2 px-4 shadow rounded-md text-white bg-purple-600 w-full">
                  Rewrite with selected keywords
                  <LucideArrowRight
                    :size="16"
                    :stroke-width="1" />
                </button>
              </div>
            </div>
          </div>
        </div>

        <button class="flex p-1.5 items-center gap-2 self-stretch">
          <LucideEqual
            :size="16"
            class="text-purple-600" />
          Make shorter
        </button>

        <button class="flex p-1.5 items-center gap-2 self-stretch">
          <LucideMenu
            :size="16"
            class="text-purple-600" />
          Make longer
        </button>

        <button class="flex p-1.5 items-center gap-2 self-stretch">
          <LucideCheckCheck
            :size="16"
            class="text-purple-600" />
          Fix spelling & grammer
        </button>
      </nav>

      <div class="text-zinc-500 text-xs p-2">Use AI to do more</div>

      <button class="flex p-1.5 items-center gap-2 self-stretch">
        <LucidePlay
          :size="16"
          class="text-purple-600" />
        Continue writing...
      </button>
    </aside>
  </div>
</template>

<script setup lang="ts">
import {
  LucideArrowBigDown,
  LucideArrowBigUp,
  LucideArrowRight,
  LucideArrowUp,
  LucideCheckCheck,
  LucideChevronRight,
  LucideEqual,
  LucideMenu,
  LucidePlay,
  LucideRefreshCcw,
  LucideRefreshCcwDot,
  LucideSparkles
} from 'lucide-vue-next'

const inputRef = ref<HTMLInputElement>()

const openMenu = ref<{ [key: string]: boolean }>({})
const closeTimers = ref<{ [key: string]: number }>({})

function open(key: string) {
  openMenu.value[key] = true
}

function close(key: string, delay = 300) {
  closeTimers.value[key] = window.setTimeout(() => {
    openMenu.value[key] = false
    delete closeTimers.value[key]
  }, delay)
}
</script>

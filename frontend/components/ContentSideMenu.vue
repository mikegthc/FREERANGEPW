<template>
  <div
    class="flex items-start h-[calc(100vh-3.5rem)] overflow-y-hidden border-l bg-white">
    <transition name="slide-fade">
      <div
        class="w-[27.5rem] h-full"
        v-if="sideMenu != null">
        <ContentSideMenuHeading
          v-if="sideMenu === 'heading'"
          @on-close="sideMenu = null" />
        <ContentSideMenuKeyword
          v-if="sideMenu === 'keywords'"
          @on-close="sideMenu = null" />
      </div>
    </transition>
    <div
      class="flex p-2 flex-col flex-shrink-0 items-start gap-2 self-stretch border-l border-zinc-200">
      <Button
        class="flex w-9 h-9 justify-center items-center bg-white text-zinc-900 hover:bg-zinc-900 hover:text-white rounded-md border border-zinc-200"
        :class="{ 'bg-zinc-900 text-white': sideMenu === 'heading' }"
        @click="toggleSideMenu('heading')">
        <LucideHeading1 class="w-4 h-4 shrink-0" />
      </Button>
      <Button
        @click="toggleSideMenu('keywords')"
        class="flex w-9 h-9 justify-center items-center bg-white text-zinc-900 hover:bg-zinc-900 hover:text-white rounded-md border border-zinc-200"
        :class="{ 'bg-zinc-900 text-white': sideMenu === 'keywords' }">
        <LucideTextSelect class="w-4 h-4 shrink-0" />
      </Button>
    </div>
  </div>
</template>

<script lang="ts" setup>
import { LucideHeading1, LucideTextSelect } from 'lucide-vue-next'

const sideMenu = ref<string | null>(null)
const toggleSideMenu = (sidemenuName: string | null) => {
  if (sideMenu.value === sidemenuName) {
    sideMenu.value = null
  } else {
    sideMenu.value = sidemenuName
  }
}
</script>

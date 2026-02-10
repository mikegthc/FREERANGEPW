<template>
  <div
    class="flex items-start h-[calc(100vh-3.5rem)] overflow-y-hidden border-l color-bg">
    <transition name="slide-fade">
      <div
        class="w-[27.5rem] h-full"
        v-if="sideMenu != null">
        <ContentSideMenuStructure
          v-if="sideMenu === 'structure'"
          @on-close="sideMenu = null" />
        <ContentSideMenuHeading
          v-if="sideMenu === 'heading'"
          @on-close="sideMenu = null" />
        <ContentSideMenuKeyword
          v-if="sideMenu === 'keywords'"
          @on-close="sideMenu = null" />
        <ContentSideMenuCompetitors
          v-if="sideMenu === 'competitors'"
          @on-close="sideMenu = null" />
      </div>
    </transition>
    <div
      class="flex p-2 flex-col flex-shrink-0 items-start gap-2 self-stretch border-l color-border">
      <TooltipProvider>
        <Tooltip>
          <TooltipTrigger as-child>
            <Button
              class="flex w-9 h-9 justify-center items-center bg-white dark:bg-zinc-900 text-zinc-900 dark:text-white hover:color-bg-primary hover:color-text-invers hover:text-white rounded-md border color-border"
              :class="{
                'text-white bg-zinc-900 dark:text-zinc-900 dark:bg-white ':
                  sideMenu === 'structure'
              }"
              aria-label="Toggle Structure Side Menu"
              @click="toggleSideMenu('structure')">
              <LucideShapes class="w-4 h-4 shrink-0" />
            </Button>
          </TooltipTrigger>
          <TooltipContent side="left">
            Structure
            <TooltipArrow
              class="fill-primary"
              :width="8" />
          </TooltipContent>
        </Tooltip>
      </TooltipProvider>

      <TooltipProvider>
        <Tooltip>
          <TooltipTrigger as-child>
            <Button
              class="flex w-9 h-9 justify-center items-center bg-white dark:bg-zinc-900 text-zinc-900 dark:text-white hover:color-bg-primary hover:color-text-invers hover:text-white rounded-md border color-border"
              :class="{
                'text-white bg-zinc-900 dark:text-zinc-900 dark:bg-white ':
                  sideMenu === 'heading'
              }"
              aria-label="Toggle Headings Side Menu"
              @click="toggleSideMenu('heading')">
              <LucideHeading1 class="w-4 h-4 shrink-0" />
            </Button>
          </TooltipTrigger>
          <TooltipContent side="left">
            Headings
            <TooltipArrow
              class="fill-primary"
              :width="8" />
          </TooltipContent>
        </Tooltip>
      </TooltipProvider>

      <TooltipProvider>
        <Tooltip>
          <TooltipTrigger as-child>
            <Button
              class="flex w-9 h-9 justify-center items-center bg-white dark:bg-zinc-900 text-zinc-900 dark:text-white hover:color-bg-primary hover:color-text-invers hover:text-white rounded-md border color-border"
              :class="{
                'text-white bg-zinc-900 dark:text-zinc-900 dark:bg-white  ':
                  sideMenu === 'keywords'
              }"
              aria-label="Toggle Keywords Side Menu"
              @click="toggleSideMenu('keywords')">
              <LucideTextSelect class="w-4 h-4 shrink-0" />
            </Button>
          </TooltipTrigger>
          <TooltipContent side="left">
            Keywords
            <TooltipArrow
              class="fill-primary"
              :width="8" />
          </TooltipContent>
        </Tooltip>
      </TooltipProvider>

      <TooltipProvider>
        <Tooltip>
          <TooltipTrigger as-child>
            <Button
              class="flex w-9 h-9 justify-center items-center bg-white dark:bg-zinc-900 text-zinc-900 dark:text-white hover:color-bg-primary hover:color-text-invers hover:text-white rounded-md border color-border"
              :class="{
                'text-white bg-zinc-900 dark:text-zinc-900 dark:bg-white  ':
                  sideMenu === 'competitors'
              }"
              aria-label="Toggle Competitors Side Menu"
              @click="toggleSideMenu('competitors')">
              <LucideGitCompare class="w-4 h-4 shrink-0" />
            </Button>
          </TooltipTrigger>
          <TooltipContent side="left">
            Competitors
            <TooltipArrow
              class="fill-primary"
              :width="8" />
          </TooltipContent>
        </Tooltip>
      </TooltipProvider>
    </div>
  </div>
</template>

<script lang="ts" setup>
import {
  LucideGitCompare,
  LucideHeading1,
  LucideShapes,
  LucideTextSelect
} from 'lucide-vue-next'
import {
  Tooltip,
  TooltipArrow,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger
} from '~/components/ui/tooltip'

const sideMenu = ref<string | null>(null)
const toggleSideMenu = (sidemenuName: string | null) => {
  if (sideMenu.value === sidemenuName) {
    sideMenu.value = null
  } else {
    sideMenu.value = sidemenuName
  }
}
</script>

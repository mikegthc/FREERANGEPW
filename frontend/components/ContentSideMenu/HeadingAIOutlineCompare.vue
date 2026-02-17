<template>
  <div class="flex-1 overflow-hidden flex px-[91px] pt-[18.5px] pb-0">
    <div
      class="flex-1 flex flex-col gap-[22.5px] w-full max-w-[1382px] mx-auto">
      <div
        v-if="isLoading"
        class="flex items-center gap-2 p-2 text-xs text-zinc-500">
        <LucideLoader class="w-4 h-4 animate-spin" />
        Loading AI outline...
      </div>

      <div
        v-else-if="isRefreshing"
        class="flex items-center gap-2 p-2 text-xs text-zinc-500">
        <LucideLoader class="w-4 h-4 animate-spin" />
        Refreshing AI outline...
      </div>

      <div
        v-else
        class="flex gap-[22.5px] flex-1 overflow-hidden">
        <!-- left side -->
        <div
          class="flex-1 flex flex-col overflow-hidden bg-white border border-[#ebecf1] rounded-[7.5px]">
          <div
            class="bg-[#fafbfd] border-b border-[#ebecf1] px-[15px] py-[11.25px] shrink-0">
            <h3 class="text-[15px] text-[#07153e] leading-[22.5px]">
              Current Structure
            </h3>
            <p class="text-[11.25px] text-[#6a738b] leading-[15px]">
              Your existing page structure
            </p>
          </div>
          <div class="flex-1 overflow-y-auto">
            <div
              v-for="heading in currentHeadingStructure"
              class="bg-red-50 h-[34.75px] px-[13.25px] py-[7.5px] flex items-center gap-[7.5px]">
              <div class="flex items-center gap-[7.5px] flex-1 pl-0 min-w-0">
                <div
                  :class="getHeadingColorClasses(heading.level)"
                  class="border rounded-[5.5px] h-[17px] px-[8.5px] py-px flex items-center justify-center text-[11.25px] font-['Geist:Medium',sans-serif] font-medium leading-[15px] shrink-0 capitalize">
                  {{ `h${heading.level}` }}
                </div>
                <div class="min-w-0">
                  <p
                    class="text-[13.125px] text-[#07153e] leading-[18.75px] truncate">
                    {{ heading.text }}
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>
        <!-- right side -->
        <div
          class="flex-1 flex flex-col overflow-hidden bg-white border border-[#ebecf1] rounded-[7.5px]">
          <div
            class="bg-[#fafbfd] border-b border-[#ebecf1] px-[15px] py-[11.25px] shrink-0">
            <h3 class="text-[15px] text-[#07153e] leading-[22.5px]">
              Suggested Structure
            </h3>
            <p class="text-[11.25px] text-[#6a738b] leading-[15px]">
              AI-optimized structure recommendations
            </p>
          </div>

          <div class="flex-1 overflow-y-auto">
            <div
              v-for="heading in aiOutline?.headings"
              class="bg-green-50 h-[34.75px] px-[13.25px] py-[7.5px] flex items-center gap-[7.5px]">
              <div class="flex items-center gap-[7.5px] flex-1 pl-0 min-w-0">
                <div
                  class="border rounded-[5.5px] h-[17px] px-[8.5px] py-px flex items-center justify-center text-[11.25px] font-['Geist:Medium',sans-serif] font-medium leading-[15px] shrink-0 capitalize"
                  :class="getHeadingColorClasses(heading.level)">
                  {{ `h${heading.level}` }}
                </div>
                <div class="min-w-0">
                  <p
                    class="text-[13.125px] text-[#07153e] leading-[18.75px] truncate">
                    {{ heading.text }}
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- Legend -->
      <div
        class="bg-[#fafbfd] border border-[#ebecf1] rounded-[7.5px] px-4 py-4 shrink-0 invisible">
        <div class="flex items-center gap-6">
          <span class="text-[11.25px] text-[#394465] leading-[15px]">
            Legend:
          </span>
          <div class="flex items-center gap-2">
            <div
              class="bg-[#00c950] rounded-[3.75px] w-[11.25px] h-[11.25px] flex items-center justify-center">
              <span class="text-white text-[10px] leading-[10px]">+</span>
            </div>
            <span class="text-[11.25px] text-[#394465] leading-[15px]">
              Added
            </span>
            <span class="text-[11.25px] text-[#9ca1b2] leading-[15px]">
              (20)
            </span>
          </div>
          <div class="flex items-center gap-2">
            <div
              class="bg-[#fb2c36] rounded-[3.75px] w-[11.25px] h-[11.25px] flex items-center justify-center">
              <span class="text-white text-[10px] leading-[10px]">−</span>
            </div>
            <span class="text-[11.25px] text-[#394465] leading-[15px]">
              Removed
            </span>
            <span class="text-[11.25px] text-[#9ca1b2] leading-[15px]">
              (43)
            </span>
          </div>
          <div class="flex items-center gap-2">
            <div
              class="bg-[#ff6900] rounded-[3.75px] w-[11.25px] h-[11.25px] flex items-center justify-center">
              <span class="text-white text-[10px] leading-[10px]">~</span>
            </div>
            <span class="text-[11.25px] text-[#394465] leading-[15px]">
              Modified
            </span>
            <span class="text-[11.25px] text-[#9ca1b2] leading-[15px]">
              (1)
            </span>
          </div>
          <div class="flex items-center gap-2">
            <div
              class="bg-[#e5e7ee] rounded-[3.75px] w-[11.25px] h-[11.25px]"></div>
            <span class="text-[11.25px] text-[#394465] leading-[15px]">
              Unchanged
            </span>
            <span class="text-[11.25px] text-[#9ca1b2] leading-[15px]">
              (0)
            </span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { LucideLoader } from 'lucide-vue-next'
import { useContentStore } from '~/store/content'

const contentStore = useContentStore()
const { aiOutline } = storeToRefs(contentStore)

const hasLoadedOnce = ref(false)
watch(
  aiOutline,
  (v) => {
    if (v) hasLoadedOnce.value = true
  },
  { immediate: true }
)

const isLoading = computed(() => !hasLoadedOnce.value && !aiOutline.value)
const isRefreshing = computed(() => hasLoadedOnce.value && !aiOutline.value)

const currentHeadingStructure =
  inject<Ref<OutlineHeading[]>>('currentHeadingStructure') ?? ref([])

const getHeadingColorClasses = (type: number) => {
  switch (type) {
    case 1:
      return 'bg-red-50 text-[#e7000b] border border-[#ffe2e2] ml-0'
    case 2:
      return 'bg-blue-50 text-[#155dfc] border border-blue-100 ml-6'
    case 3:
      return 'bg-green-50 text-[#00a63e] border border-green-100 ml-12'
    default:
      return 'color-border color-bg-subtle ml-20'
  }
}
</script>

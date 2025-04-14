<template>
  <Popover>
    <PopoverTrigger as-child>
      <div class="flex gap-2 items-center border px-3 py-1.5 rounded-md cursor-pointer w-full hover:bg-accent">
        <span class="text-xs text-muted-foreground">Similarity</span>
        <LucideChevronDown class="size-4 text-muted-foreground" />
      </div>
    </PopoverTrigger>
    <PopoverContent class="w-80">
      <div class="grid gap-4">
        <div class="space-y-2">
          <h4 class="font-medium leading-none">Similarity</h4>
          <p class="text-sm text-muted-foreground">
            Filter by similarity score (%)
          </p>
        </div>
        <div class="grid gap-2">
          <div class="grid grid-cols-3 items-center gap-4">
            <div class="flex gap-2 col-span-3 items-center">
              <div class="text-xs whitespace-nowrap font-medium">
                {{ sliderMin }}%
              </div>
              <div class="relative w-full flex-1">
                <input 
                  type="range" 
                  min="0" 
                  max="100" 
                  step="1" 
                  v-model.number="sliderMin" 
                  class="w-full"
                  @input="validateMinMax"
                />
                <input 
                  type="range" 
                  min="0" 
                  max="100" 
                  step="1" 
                  v-model.number="sliderMax" 
                  class="w-full"
                  @input="validateMinMax"
                />
              </div>
              <div class="text-xs whitespace-nowrap font-medium">
                {{ sliderMax }}%
              </div>
            </div>
          </div>
          <div class="flex justify-between pt-2">
            <Button
              variant="outline"
              @click="handleResetClick"
              type="button"
              class="text-xs px-3 py-1.5">
              Reset
            </Button>
            <Button
              @click="handleApplyClick"
              type="button"
              class="text-xs px-3 py-1.5">
              Apply
            </Button>
          </div>
        </div>
      </div>
    </PopoverContent>
  </Popover>
</template>

<script setup lang="ts">
import { LucideChevronDown } from 'lucide-vue-next'
import { ref } from 'vue'
import { Button } from '~/components/ui/button'
import {
  Popover,
  PopoverContent,
  PopoverTrigger
} from '~/components/ui/popover'

const sliderMin = ref(0);
const sliderMax = ref(100);
const emit = defineEmits(['applyFilter', 'resetFilter']);

const validateMinMax = () => {
  // Ensure min doesn't exceed max
  if (sliderMin.value > sliderMax.value) {
    sliderMin.value = sliderMax.value;
  }
  
  // Ensure max doesn't go below min
  if (sliderMax.value < sliderMin.value) {
    sliderMax.value = sliderMin.value;
  }
}

const handleResetClick = () => {
  sliderMin.value = 0;
  sliderMax.value = 100;
  emit('resetFilter');
}

const handleApplyClick = () => {
  emit('applyFilter', [sliderMin.value, sliderMax.value]);
}
</script>

<style scoped>
input[type="range"] {
  -webkit-appearance: none;
  width: 100%;
  height: 2px;
  border-radius: 5px;
  background-color: hsl(var(--primary) / 0.2);
  outline: none;
  position: absolute;
  pointer-events: none;
  margin: 10px 0;
}

input[type="range"]::-webkit-slider-thumb {
  -webkit-appearance: none;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: hsl(var(--background));
  border: 1px solid hsl(var(--primary) / 0.5);
  cursor: pointer;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
  pointer-events: auto;
}

input[type="range"]::-moz-range-thumb {
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: hsl(var(--background));
  border: 1px solid hsl(var(--primary) / 0.5);
  cursor: pointer;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
  pointer-events: auto;
}

input[type="range"]::-webkit-slider-runnable-track,
input[type="range"]::-moz-range-track {
  width: 100%;
  height: 2px;
  background: transparent;
  border: none;
}
</style> 
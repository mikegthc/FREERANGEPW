<template>
  <div class="slider-container w-full relative">
    <div class="slider-track h-1.5 w-full rounded-full bg-primary/20"></div>
    <div 
      class="slider-range absolute h-1.5 bg-primary rounded-full"
      :style="{ left: `${rangeStart}%`, width: `${rangeWidth}%` }"></div>
    <input 
      v-for="(val, index) in localValues" 
      :key="index"
      type="range"
      class="slider-thumb absolute w-full h-1.5 opacity-0 cursor-pointer"
      :min="0"
      :max="max"
      :step="step"
      v-model.number="localValues[index]"
      @input="updateValues"
    />
    <div 
      v-for="(val, index) in localValues" 
      :key="`thumb-${index}`"
      class="slider-thumb-indicator absolute h-4 w-4 rounded-full border border-primary/50 bg-background shadow"
      :style="{ left: `${(val / max) * 100}%` }"></div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'

const props = defineProps({
  defaultValue: {
    type: Array,
    default: () => [0]
  },
  max: {
    type: Number,
    default: 100
  },
  step: {
    type: Number,
    default: 1
  },
  minStepsBetweenThumbs: {
    type: Number,
    default: 1
  }
})

const emit = defineEmits(['update:modelValue'])

const localValues = ref([...props.defaultValue])

// Watch for model value changes
const modelValue = defineModel('modelValue')
watch(modelValue, (newVal) => {
  if (newVal) {
    localValues.value = [...newVal]
  }
})

// Make sure thumbs maintain minimum distance
const updateValues = () => {
  // For two thumbs, ensure minimum distance
  if (localValues.value.length === 2) {
    const minDistance = (props.minStepsBetweenThumbs * props.step)
    
    // If thumbs are too close, adjust them
    if (localValues.value[1] - localValues.value[0] < minDistance) {
      if (localValues.value[0] > props.defaultValue[0]) {
        localValues.value[1] = localValues.value[0] + minDistance
      } else {
        localValues.value[0] = localValues.value[1] - minDistance
      }
    }
    
    // Sort values in ascending order
    localValues.value.sort((a, b) => a - b)
  }
  
  // Emit the updated value
  emit('update:modelValue', localValues.value)
}

// Compute the visual position of the range
const rangeStart = computed(() => {
  if (localValues.value.length > 1) {
    return (localValues.value[0] / props.max) * 100
  }
  return 0
})

const rangeWidth = computed(() => {
  if (localValues.value.length > 1) {
    return ((localValues.value[1] - localValues.value[0]) / props.max) * 100
  }
  return (localValues.value[0] / props.max) * 100
})

// Initialize with default values
watch(() => props.defaultValue, (newVal) => {
  localValues.value = [...newVal]
  updateValues()
}, { immediate: true })
</script>

<style scoped>
.slider-container {
  height: 24px;
  display: flex;
  align-items: center;
  margin-top: 10px;
  margin-bottom: 10px;
}

.slider-track, .slider-range {
  position: absolute;
  top: 50%;
  transform: translateY(-50%);
}

.slider-thumb-indicator {
  position: absolute;
  top: 50%;
  transform: translate(-50%, -50%);
  z-index: 1;
}
</style> 
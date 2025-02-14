<template>
  <div class="collapse_container">
    <div
      class="collapse_content"
      :class="{ active: collapseOpen }"
      ref="content">
      <slot />
    </div>
    <Button
      class="font-normal px-0 py-1 mt-2"
      variant="link"
      size="sm"
      v-if="collapseAvailable"
      @click="collapseChange">
      <LucideChevronDown
        :stroke-width="1"
        :size="16"
        class="mr-1 readmore-icon"
        :class="{ 'rotate-180': collapseOpen }" />
      <span class="underline">Read More</span>
    </Button>
  </div>
</template>

<script setup>
import { LucideChevronDown, LucideChevronUp } from 'lucide-vue-next'
const emit = defineEmits(['update:modelValue'])
const content = ref(null)
const collapseAvailable = ref(false)
const collapseOpen = defineModel({ default: false })
onMounted(() => {
  const clientHeight = content.value.clientHeight
  if (clientHeight > 200) {
    collapseAvailable.value = true
  }
})

const collapseChange = () => {
  emit('update:modelValue', !collapseOpen.value)
  //collapseOpen.value = !collapseOpen.value
}
</script>

<style lang="scss">
.readmore-icon {
  transition: transform 0.5s;
}

.collapse_content {
  max-height: 220px;
  height: auto;
  overflow: hidden;
  &.active {
    max-height: initial;
  }
  .markdown_viewer {
    * {
      font-size: 0.75rem;
    }

    h1,
    h2,
    h4,
    h4,
    h5,
    h6,
    ul,
    ol,
    p {
      font-size: 0.75rem;
      line-height: 1rem;
      margin: 0;
    }
    ul li,
    ol li {
      margin: 0;
    }
  }
}
</style>

<template>
  <div
    class="grid gap-2"
    :class="`grid-cols-${colCount}`"
    :style="{
      gridTemplateColumns: gridTemplateCoulumnStyle,
      width: gridWithStyle
    }">
    <DocumentCompetitorAnalysisGridItem
      v-for="(item, index) in competitors"
      :item="item"
      :accordionOpenStates="accordionOpenStates"
      @accordionStateChange="accordionStateChange"
      :collapseOpenStates="collapseOpenStates"
      @collapseStateChange="collapseStateChange"
      @minimizeGrid="minimizeGrid"
      :columnNumber="index + 1"
      :key="item.number" />
  </div>
</template>

<script lang="ts" setup>
const props = defineProps<{
  competitors: Competitor[]
}>()

const colCount = props.competitors.length

const gridWidthControlArray = ref([...Array(colCount).keys()].map(() => true))

const gridTemplateCoulumnStyle = computed(() => {
  return gridWidthControlArray.value
    .map((e) => (e ? '360px' : '50px'))
    .join(' ')
})

const gridWithStyle = computed(
  () => colCount * 360 + (colCount - 1) * 8 + 16 + 'px'
)

const accordionOpenStates = ref<CompetitorAccordionOpenStates>({
  kf: true,
  headlines: true,
  faq: true,
  images: true,
  tables: true
})

const collapseOpenStates = ref<CompetitorAccordionOpenStates>({
  kf: false,
  headlines: false,
  faq: false,
  images: false,
  tables: false
})

const accordionStateChange = (states: CompetitorAccordionOpenStates) => {
  accordionOpenStates.value = states
}

const collapseStateChange = (states: CompetitorAccordionOpenStates) => {
  collapseOpenStates.value = states
}

const minimizeGrid = (number: number, state: boolean) => {
  let targetIndex = number - 1
  if (number - 1 > gridWidthControlArray.value.length) {
    targetIndex = gridWidthControlArray.value.length - 1
  }
  gridWidthControlArray.value = [...gridWidthControlArray.value].map(
    (e, index) => {
      return index === targetIndex ? state : e
    }
  )
}
</script>

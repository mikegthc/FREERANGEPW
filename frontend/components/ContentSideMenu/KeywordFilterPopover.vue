<template>
  <Popover v-model:open="isFilterOpen">
    <PopoverTrigger as-child>
      <Button
        variant="outline"
        size="sm"
        class="relative !h-7 !w-7 !p-0 shrink-0"
        :class="{ 'bg-accent': hasActiveFilters }"
        aria-label="Keyword filters">
        <LucideSlidersHorizontal class="w-4 h-4" />

        <span
          v-if="activeFilterCount > 0"
          class="absolute -top-1 -right-1 flex items-center justify-center w-4 h-4 text-[10px] font-semibold text-white bg-black rounded-full">
          {{ activeFilterCount }}
        </span>
      </Button>
    </PopoverTrigger>

    <PopoverContent
      class="w-[300px] p-3"
      align="end">
      <div class="space-y-3">
        <!-- Rankability Filter -->
        <div>
          <p class="text-xs font-semibold mb-2">Rankability</p>

          <label
            v-for="level in rankabilityLevels"
            :key="level.value"
            class="flex p-1 items-center gap-2 cursor-pointer hover:bg-accent/50">
            <Checkbox
              :modelValue="rankabilityFilters.includes(level.value)"
              @update:modelValue="
                (checked) => toggleRankabilityFilter(level.value, !!checked)
              " />
            <div
              class="w-4 h-1.5 rounded"
              :class="level.color" />
            <span class="text-xs">{{ level.value }}</span>
            <span class="text-xs text-muted-foreground ml-auto">
              {{ level.label }}
            </span>
          </label>
        </div>

        <div class="border-t border-border" />

        <!-- Opportunity Filter -->
        <div>
          <p class="text-xs font-semibold mb-2">Opportunity</p>

          <label
            v-for="level in opportunityLevels"
            :key="level.value"
            class="flex p-1 items-center gap-2 cursor-pointer hover:bg-accent/50">
            <Checkbox
              :modelValue="opportunityFilters.includes(level.value)"
              @update:modelValue="
                (checked) => toggleOpportunityFilter(level.value, !!checked)
              " />
            <div
              class="w-4 h-1.5 rounded"
              :class="level.color" />
            <span class="text-xs">{{ level.value }}</span>
            <span class="text-xs text-muted-foreground ml-auto">
              {{ level.label }}
            </span>
          </label>
        </div>

        <div class="border-t border-border" />

        <!-- Strategic Fit Filter -->
        <div>
          <p class="text-xs font-semibold mb-2">Strategic Fit</p>

          <label
            v-for="level in strategicFitLevels"
            :key="level.value"
            class="flex p-1 items-center gap-2 cursor-pointer hover:bg-accent/50">
            <Checkbox
              :modelValue="strategicFitFilters.includes(level.value)"
              @update:modelValue="
                (checked) => toggleStrategicFitFilter(level.value, !!checked)
              " />
            <div
              class="w-4 h-1.5 rounded"
              :class="level.color" />
            <span class="text-xs">{{ level.value }}</span>
            <span class="text-xs text-muted-foreground ml-auto">
              {{ level.label }}
            </span>
          </label>
        </div>

        <!-- Clear Filters -->
        <template v-if="hasActiveFilters">
          <div class="border-t border-border" />
          <button
            class="w-full text-center text-xs font-medium hover:underline cursor-pointer"
            @click="clearAllFilters">
            Clear Filters
          </button>
        </template>
      </div>
    </PopoverContent>
  </Popover>
</template>

<script setup lang="ts">
import { LucideSlidersHorizontal } from 'lucide-vue-next'

type MetricLevel = 'High' | 'Medium' | 'Low'

const emit = defineEmits(['applyFilters'])

const isFilterOpen = ref(false)
const usageFilter = ref<'all' | 'used' | 'unused'>('all')
const rankabilityFilters = ref<MetricLevel[]>([])
const opportunityFilters = ref<MetricLevel[]>([])
const strategicFitFilters = ref<MetricLevel[]>([])

const rankabilityLevels = [
  {
    value: 'High' as MetricLevel,
    color: 'bg-emerald-500',
    label: '🚀 Quick win'
  },
  {
    value: 'Medium' as MetricLevel,
    color: 'bg-amber-500',
    label: '🌤️ Moderate'
  },
  { value: 'Low' as MetricLevel, color: 'bg-red-500', label: '🥊 Competitive' }
]

const opportunityLevels = [
  {
    value: 'High' as MetricLevel,
    color: 'bg-emerald-500',
    label: '🎯 High-impact'
  },
  {
    value: 'Medium' as MetricLevel,
    color: 'bg-amber-500',
    label: '📌 Good supporting keyword'
  },
  {
    value: 'Low' as MetricLevel,
    color: 'bg-red-500',
    label: '🌱 Niche keyword'
  }
]

const strategicFitLevels = [
  {
    value: 'High' as MetricLevel,
    color: 'bg-emerald-500',
    label: '🏆 Core keyword'
  },
  {
    value: 'Medium' as MetricLevel,
    color: 'bg-amber-500',
    label: '🤝 Supporting keyword'
  },
  {
    value: 'Low' as MetricLevel,
    color: 'bg-red-500',
    label: '🔄 Consider another page'
  }
]

const hasActiveFilters = computed(() => {
  return (
    usageFilter.value !== 'all' ||
    rankabilityFilters.value.length > 0 ||
    opportunityFilters.value.length > 0 ||
    strategicFitFilters.value.length > 0
  )
})

const activeFilterCount = computed(() => {
  return (
    (usageFilter.value !== 'all' ? 1 : 0) +
    rankabilityFilters.value.length +
    opportunityFilters.value.length +
    strategicFitFilters.value.length
  )
})

function toggleRankabilityFilter(value: MetricLevel, checked: boolean) {
  console.log('toggleRankabilityFilter', value, checked)
  toggleFilter(rankabilityFilters, value, checked)
}

function toggleOpportunityFilter(value: MetricLevel, checked: boolean) {
  toggleFilter(opportunityFilters, value, checked)
}

function toggleStrategicFitFilter(value: MetricLevel, checked: boolean) {
  toggleFilter(strategicFitFilters, value, checked)
}

function toggleFilter(
  filterRef: Ref<MetricLevel[]>,
  value: MetricLevel,
  checked: boolean
) {
  if (checked) {
    if (!filterRef.value.includes(value)) {
      filterRef.value.push(value)
    }
  } else {
    filterRef.value = filterRef.value.filter((v) => v !== value)
  }
  emit('applyFilters', {
    rankabilityFilters: rankabilityFilters.value,
    opportunityFilters: opportunityFilters.value,
    strategicFitFilters: strategicFitFilters.value
  })
}

const clearAllFilters = () => {
  usageFilter.value = 'all'
  rankabilityFilters.value = []
  opportunityFilters.value = []
  strategicFitFilters.value = []
  emit('applyFilters', {
    rankabilityFilters: [],
    opportunityFilters: [],
    strategicFitFilters: []
  })
}
</script>

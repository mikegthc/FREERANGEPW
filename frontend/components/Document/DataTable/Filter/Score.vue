<template>
  <Popover v-model:open="isComboOpen">
    <PopoverTrigger as-child>
      <div
        class="w-full p-2 border rounded cursor-pointer flex justify-between items-center gap-3">
        <div
          class="flex"
          v-if="selectedLabel.length > 0">
          Score: {{ selectedLabel }}
        </div>
        <div
          v-else
          class="color-text-muted">
          Score %
        </div>
        <LucideX
          :size="12"
          :stroke-width="1"
          @click.stop="resetFilter"
          v-if="selectedLabel.length > 0" />
        <LucideChevronDown
          v-else
          :size="12"
          :stroke-width="1" />
      </div>
    </PopoverTrigger>
    <PopoverContent class="w-[300px] p-3">
      <Command>
        <CommandList>
          <CommandGroup>
            <CommandItem
              v-for="(item, index) in data"
              :key="index"
              :value="item.label"
              @select="itemSelected(item)">
              <div class="flex gap-2 w-full justify-between">
                <span>{{ item.label }}</span>
                <span>{{ item.label2 }}</span>
              </div>
            </CommandItem>
          </CommandGroup>
        </CommandList>
        <hr class="my-3" />
        <div class="grid grid-cols-2 gap-2 mb-2 px-1">
          <div>
            <Input
              type="number"
              placeholder="Min"
              v-model="customMin" />
          </div>
          <div>
            <Input
              type="number"
              placeholder="Max"
              v-model="customMax" />
          </div>
        </div>

        <Button
          class="w-full"
          @click="onButtonClick">
          Apply
        </Button>
      </Command>
    </PopoverContent>
  </Popover>
</template>

<script setup>
import { LucideChevronDown, LucideX } from 'lucide-vue-next'

const emit = defineEmits(['applyFilter'])

const isComboOpen = ref(false)

const selectedLabel = ref('')

const data = [
  { label: 'Excellent', label2: '85-100%', value: [85, 100] },
  { label: 'Strong', label2: '70-84%', value: [70, 84] },
  { label: 'Moderate', label2: '50-69%', value: [50, 69] },
  { label: 'Basic', label2: '30-49%', value: [30, 49] },
  { label: 'Supplementary', label2: '15-29%', value: [15, 29] },
  { label: 'Low', label2: '0-14%', value: [0, 14] }
]

const customMin = ref('')
const customMax = ref('')

const itemSelected = (item) => {
  selectedLabel.value = item.label
  emit('applyFilter', item.value)
  isComboOpen.value = false
}

const onButtonClick = () => {
  if (customMin.value < customMax.value) {
    selectedLabel.value = `${customMin.value} - ${customMax.value}`
    emit('applyFilter', [customMin.value, customMax.value])
    isComboOpen.value = false
  }
}

const resetFilter = () => {
  selectedLabel.value = ''
  customMin.value = ''
  customMax.value = ''
  emit('applyFilter', [])
  isComboOpen.value = false
}
</script>
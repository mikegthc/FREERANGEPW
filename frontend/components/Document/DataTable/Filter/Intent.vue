<template>
  <Popover v-model:open="isComboOpen">
    <PopoverTrigger as-child>
      <div
        class="w-full p-2 border rounded cursor-pointer flex justify-between items-center gap-3">
        <div
          class="flex"
          v-if="appliedOptions.length > 0">
          <span v-if="appliedOptions.length > 1">
            Intent: {{ appliedOptions.length }} selected
          </span>
          <span v-else>Intent: {{ appliedOptions[0] }}</span>
        </div>
        <div
          v-else
          class="color-text-muted">
          Intent
        </div>
        <LucideX
          :size="12"
          :stroke-width="1"
          @click.stop="resetFilter"
          v-if="appliedOptions.length > 0" />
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
              :key="item.value"
              :value="item.value">
              <div class="flex gap-2 w-full">
                <Checkbox
                  :id="`command_${index}`"
                  @update:modelValue="handleChange($event, item)"
                  :modelValue="selectedOptions.includes(item.value)" />
                <label :for="`command_${index}`">{{ item.label }}</label>
              </div>
            </CommandItem>
          </CommandGroup>
        </CommandList>
        <hr class="my-3" />
        <Button
          class="w-full"
          @click="applyFilter">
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
const labelValue = ref('')

const data = [
  { label: 'Informational', value: 'I' },
  { label: 'Navigational', value: 'N' },
  { label: 'Commercial', value: 'C' },
  { label: 'Transactional', value: 'T' }
]

const selectedOptions = ref([])
const appliedOptions = ref([])

const handleChange = (e, item) => {
  const index = selectedOptions.value.indexOf(item.value)

  if (e === true) {
    if (selectedOptions.value.indexOf(item.value) === -1) {
      selectedOptions.value.push(item.value)
    }
  } else {
    if (index != -1) {
      selectedOptions.value.splice(index, 1)
    }
  }
}

const applyFilter = () => {
  emit('applyFilter', selectedOptions.value)
  isComboOpen.value = false
  appliedOptions.value = selectedOptions.value
}

const resetFilter = () => {
  appliedOptions.value = []
  selectedOptions.value = []
  emit('applyFilter', selectedOptions.value)
  isComboOpen.value = false
}
</script>

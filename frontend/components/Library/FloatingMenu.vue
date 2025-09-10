<template>
  <div
    v-if="visible"
    :style="menuStyle"
    class="floating-menu"
    @mouseenter="onEnter"
    @mouseleave="onLeave">
    <DropdownMenu v-model:open="menuOpened">
      <DropdownMenuTrigger as-child>
        <Button
          variant="ghost"
          class="p-0 h-6">
          <LucideGripVertical
            stroke-width="1"
            :size="18" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent class="w-56">
        <DropdownMenuGroup>
          <DropdownMenuItem @click="dropdownAction('p')">Text</DropdownMenuItem>
          <DropdownMenuItem @click="dropdownAction('h1')">
            Heading1
          </DropdownMenuItem>
          <DropdownMenuItem @click="dropdownAction('h2')">
            Heading2
          </DropdownMenuItem>
          <DropdownMenuItem @click="dropdownAction('h3')">
            Heading3
          </DropdownMenuItem>
          <DropdownMenuItem @click="dropdownAction('ul')">
            Bulleted List
          </DropdownMenuItem>
          <DropdownMenuItem @click="dropdownAction('ol')">
            Numbered List
          </DropdownMenuItem>
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
      </DropdownMenuContent>
    </DropdownMenu>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'
import { LucideGripVertical, LucidePlus } from 'lucide-vue-next'

const props = defineProps({
  editor: Object,
  targetNode: Object
})

const menuOpened = defineModel(false)
const visible = ref(true)
const menuStyle = computed(() => {
  if (!props.targetNode) return {}
  const rect = props.targetNode.getBoundingClientRect()
  return {
    position: 'absolute',
    top: `${rect.top + window.scrollY + 2}px`,
    left: `${rect.left + window.scrollX}px`,
    zIndex: 1000, // bring above other elements
    pointerEvents: 'auto' // make it clickable
  }
})

const emit = defineEmits(['hover-state', 'dropdown-action'])

const dropdownAction = (action) => {
  emit('dropdown-action', action)
}

function onEnter() {
  emit('hover-state', true)
}
function onLeave() {
  if (menuOpened.value != true) {
    emit('hover-state', false)
  }
}

// Logic to show/hide the menu based on hover events
</script>

<style>
.floating-menu {
  /* Style your floating menu */
}
</style>

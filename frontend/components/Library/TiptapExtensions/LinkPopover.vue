<template>
  <Teleport to="body">
    <div
      v-if="isOpen && editor && (linkElement || position)"
      ref="popoverRef"
      class="fixed z-50 bg-white rounded-md border border-border shadow-lg"
      :style="popoverStyle">
      <div class="flex items-center gap-1 p-1">
        <!-- Display mode: Show URL as truncated div -->

        <div
          class="flex items-center h-7 gap-2 px-2 rounded text-xs text-foreground w-[320px]"
          v-if="!isEditing">
          <span class="truncate">{{ urlValue || 'No URL' }}</span>
        </div>
        <!-- Edit mode: Show input field -->
        <input
          v-else
          ref="urlInputRef"
          v-model="urlValue"
          placeholder="Enter URL"
          class="flex-1 h-7 px-2 text-xs border-0 outline-none bg-transparent min-w-[320px] text-foreground placeholder:text-muted-foreground"
          @keydown.enter="handleSaveUrl"
          @keydown.escape="handleCancelEdit" />
        <div class="flex items-center gap-1">
          <!-- Edit mode: Show only check and X icons -->
          <template v-if="isEditing">
            <button
              class="w-7 h-7 flex items-center justify-center rounded-md hover:bg-muted transition-colors text-muted-foreground cursor-pointer"
              @click="handleCancelEdit"
              title="Cancel"
              aria-label="Cancel">
              <LucideX
                :size="16"
                :stroke-width="2" />
            </button>
            <button
              class="w-7 h-7 flex items-center justify-center rounded-md hover:bg-muted transition-colors text-muted-foreground cursor-pointer"
              @click="handleSaveUrl"
              title="Save URL">
              <LucideCheck
                :size="16"
                :stroke-width="2" />
            </button>
          </template>
          <!-- Display mode: Show all buttons (only if link exists) -->
          <template v-else>
            <button
              v-if="linkHref"
              class="w-7 h-7 flex items-center justify-center rounded-md hover:bg-muted transition-colors text-muted-foreground cursor-pointer"
              @click="handleOpenInNewTab"
              title="Open in new tab">
              <LucideExternalLink
                :size="16"
                :stroke-width="2" />
            </button>
            <button
              v-if="linkHref"
              class="w-7 h-7 flex items-center justify-center rounded-md hover:bg-muted transition-colors text-muted-foreground cursor-pointer"
              @click="enterEditMode"
              title="Edit link">
              <LucidePencil
                :size="16"
                :stroke-width="2" />
            </button>
            <button
              v-if="linkHref"
              class="w-7 h-7 flex items-center justify-center rounded-md hover:bg-muted transition-colors text-muted-foreground cursor-pointer"
              @click="handleRemoveLink"
              title="Remove link">
              <LucideTrash2
                :size="16"
                :stroke-width="2" />
            </button>
          </template>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<script setup lang="ts">
import { ref, computed, watch, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { Editor } from '@tiptap/vue-3'
import {
  LucideCheck,
  LucideX,
  LucidePencil,
  LucideExternalLink,
  LucideUnlink,
  LucideTrash2
} from 'lucide-vue-next'
import { Input } from '~/components/ui/input'

interface Props {
  editor: Editor | null
  isOpen: boolean
  linkElement: HTMLElement | null
  linkHref: string | null
  position?: { top: number; left: number } | null
}

const props = defineProps<Props>()

const emit = defineEmits<{
  (e: 'close'): void
}>()

const popoverRef = ref<HTMLElement | null>(null)
const urlInputRef = ref<InstanceType<typeof Input> | null>(null)
const popoverStyle = ref<{ top: string; left: string }>({
  top: '0px',
  left: '0px'
})
const urlValue = ref<string>('')
const originalUrlValue = ref<string>('')
const isEditing = ref<boolean>(false)

const updatePosition = () => {
  if (!popoverRef.value) return

  let top: number
  let left: number

  // If we have a position prop (creating new link), use it
  if (props.position) {
    top = props.position.top
    left = props.position.left
  } else if (props.linkElement) {
    // If we have a link element (editing existing link), use its position
    const linkRect = props.linkElement.getBoundingClientRect()
    top = linkRect.bottom + 8
    left = linkRect.left
  } else {
    return
  }

  const popoverRect = popoverRef.value.getBoundingClientRect()
  const viewportWidth = window.innerWidth
  const viewportHeight = window.innerHeight

  // Adjust if popover would go off screen
  if (left + popoverRect.width > viewportWidth) {
    left = viewportWidth - popoverRect.width - 8
  }
  if (left < 8) {
    left = 8
  }

  // If popover would go off bottom, position above
  if (top + popoverRect.height > viewportHeight) {
    if (props.linkElement) {
      const linkRect = props.linkElement.getBoundingClientRect()
      top = linkRect.top - popoverRect.height - 8
    } else {
      top = top - popoverRect.height - 8
    }
  }
  if (top < 8) {
    top = 8
  }

  popoverStyle.value = {
    top: `${top}px`,
    left: `${left}px`
  }
}

watch(
  () => [props.isOpen, props.linkElement, props.linkHref, props.position],
  async () => {
    if (props.isOpen && (props.linkElement || props.position)) {
      // Update URL value when popover opens
      urlValue.value = props.linkHref || ''
      originalUrlValue.value = props.linkHref || ''
      // If creating new link (no linkHref), start in edit mode
      isEditing.value = !props.linkHref
      await nextTick()
      updatePosition()
      // If starting in edit mode, focus the input
      if (isEditing.value) {
        setTimeout(() => {
          urlInputRef.value?.focus()
          if (popoverRef.value) {
            const inputElement = popoverRef.value.querySelector(
              'input'
            ) as HTMLInputElement | null
            if (inputElement) {
              inputElement.select()
            }
          }
        }, 50)
      }
    }
  },
  { immediate: true }
)

watch(
  () => props.isOpen,
  (isOpen) => {
    if (isOpen) {
      window.addEventListener('scroll', updatePosition, true)
      window.addEventListener('resize', updatePosition)
      nextTick(() => updatePosition())
    } else {
      window.removeEventListener('scroll', updatePosition, true)
      window.removeEventListener('resize', updatePosition)
    }
  }
)

const enterEditMode = () => {
  isEditing.value = true
  originalUrlValue.value = urlValue.value
  nextTick(() => {
    setTimeout(() => {
      urlInputRef.value?.focus()
      // Find the actual input element and select its text
      if (popoverRef.value) {
        const inputElement = popoverRef.value.querySelector(
          'input'
        ) as HTMLInputElement | null
        if (inputElement) {
          inputElement.select()
        }
      }
    }, 50)
  })
}

const handleCancelEdit = () => {
  urlValue.value = originalUrlValue.value
  isEditing.value = false
}

const handleSaveUrl = () => {
  if (!props.editor) return

  const newUrl = urlValue.value.trim()

  if (!newUrl) {
    // If URL is empty and we're editing an existing link, remove it
    if (props.linkHref) {
      props.editor.chain().focus().extendMarkRange('link').unsetLink().run()
    }
    // If creating new link and URL is empty, just close
  } else {
    // If creating new link or URL has changed
    if (!props.linkHref || newUrl !== props.linkHref) {
      props.editor
        .chain()
        .focus()
        .extendMarkRange('link')
        .setLink({ href: newUrl })
        .run()
    }
  }

  isEditing.value = false
  emit('close')
}

const handleOpenInNewTab = () => {
  if (props.linkHref) {
    window.open(props.linkHref, '_blank', 'noopener,noreferrer')
  }
  emit('close')
}

const handleRemoveLink = () => {
  if (!props.editor) return

  props.editor.chain().focus().extendMarkRange('link').unsetLink().run()
  emit('close')
}

// Close popover when clicking outside
const handleClickOutside = (event: MouseEvent) => {
  if (
    props.isOpen &&
    popoverRef.value &&
    !popoverRef.value.contains(event.target as Node) &&
    (!props.linkElement || !props.linkElement.contains(event.target as Node))
  ) {
    emit('close')
  }
}

onMounted(() => {
  document.addEventListener('mousedown', handleClickOutside)
})

onBeforeUnmount(() => {
  document.removeEventListener('mousedown', handleClickOutside)
  window.removeEventListener('scroll', updatePosition, true)
  window.removeEventListener('resize', updatePosition)
})
</script>

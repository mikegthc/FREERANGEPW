<template>
  <div>
    <div
      class="border border-dashed rounded-md"
      :class="{ 'border-0': mode === 'preview' }">
      <div
        class="flex justify-between items-center border-b border-dashed p-2"
        v-if="mode === 'edit'">
        <div class="uppercase text-xs color-icon-muted">
          {{ sectionTitle }}
        </div>
        <div class="flex gap-1">
          <TooltipProvider>
            <Tooltip>
              <TooltipTrigger as-child>
                <Button
                  :variant="'ghost'"
                  class="p-1 h-6"
                  aria-label="Toggle preview"
                  @click="togglePreview">
                  <LucideEye
                    v-if="previewState"
                    :stroke-width="1"
                    :size="16" />
                  <LucideEyeOff
                    v-else
                    :stroke-width="1"
                    :size="16" />
                </Button>
              </TooltipTrigger>
              <TooltipContent>
                <p>{{ previewState ? 'Hide preview' : 'Show preview' }}</p>
              </TooltipContent>
            </Tooltip>
          </TooltipProvider>
          <TooltipProvider v-if="previewState && !isEditing">
            <Tooltip>
              <TooltipTrigger as-child>
                <Button
                  :variant="'ghost'"
                  class="p-1 h-6"
                  aria-label="Edit section"
                  @click="startEditing">
                  <LucideSquarePen
                    :stroke-width="1"
                    :size="16" />
                </Button>
              </TooltipTrigger>
              <TooltipContent>
                <p>Edit section</p>
              </TooltipContent>
            </Tooltip>
          </TooltipProvider>
        </div>
      </div>

      <div
        v-if="previewState && !isEditing"
        class="p-4 text-sm">
        <MarkdownViewer :markdown="sectionText" />
      </div>
    </div>
    <div
      class="relative"
      v-if="isEditing">
      <ClientOnly v-if="mode === 'edit'">
        <div class="absolute flex right-1 top-1 gap-3 px-2 py-1 z-50">
          <Button
            variant="secondary"
            class="h-7"
            @click="cancelEdit">
            Cancel
          </Button>
          <Button
            class="h-7"
            :disabled="textChanged"
            @click="saveChanges">
            Save
          </Button>
        </div>
        <LibraryQuillEditor v-model="editContent" />
      </ClientOnly>
    </div>

    <!-- Confirmation Dialog -->
    <Dialog v-model:open="showCancelDialog">
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Discard Changes?</DialogTitle>
          <DialogDescription>
            You have unsaved changes. If you cancel now, you will lose all your
            changes. Are you sure you want to continue?
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button
            variant="outline"
            @click="cancelCancelDialog">
            Keep Editing
          </Button>
          <Button
            variant="destructive"
            @click="confirmCancel">
            Discard Changes
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  </div>
</template>

<script lang="ts" setup>
import { LucideEye, LucideEyeOff, LucideSquarePen } from 'lucide-vue-next'
import { useToast } from '../ui/toast'
import { useDocumentStore } from '~/store/document'
import MarkdownViewer from '../MarkdownViewer.vue'
import DOMPurify from 'dompurify'
import { eventbus } from '~/utils/eventbus'

const props = defineProps({
  editText: {
    type: String,
    required: true
  },
  section: {
    type: String,
    required: true
  },
  sectionTitle: {
    type: String,
    required: false
  },
  mode: {
    type: String
  },
  previewState: {
    type: Boolean
  }
})

const mode = computed(() => props.mode)

const emit = defineEmits(['update:editText', 'update:previewState'])

const { toast } = useToast()
const { updateSectionText, updateSectionDisplay } = useDocumentStore()
const isEditing = ref(false)
const sectionText = ref(props.editText)
const editContent = ref(props.editText)
const showCancelDialog = ref(false)

const previewState = ref(props.previewState)

const route = useRoute()
const documentID = <string>route.params.id

const emitEditState = () => {
  eventbus.emit('document:section-edit-state', {
    documentId: documentID,
    section: props.section,
    isEditing: isEditing.value,
    dirty: editContent.value !== props.editText
  })
}

const startEditing = () => {
  editContent.value = sectionText.value
  isEditing.value = true
  emitEditState()
}

const cancelEdit = () => {
  // Check if there are unsaved changes
  if (editContent.value !== props.editText) {
    showCancelDialog.value = true
  } else {
    // No changes, cancel directly
    confirmCancel()
  }
}

const confirmCancel = () => {
  editContent.value = props.editText
  isEditing.value = false
  showCancelDialog.value = false
  emitEditState()

  eventbus.emit('document:discard-section-edits-confirmed', {
    documentId: documentID,
    section: props.section,
    reason: 'preview'
  })
}

const cancelCancelDialog = () => {
  showCancelDialog.value = false
  eventbus.emit('document:discard-section-edits-cancelled', {
    documentId: documentID,
    section: props.section,
    reason: 'preview'
  })
}

const saveChanges = async () => {
  // First, update the local state and exit editing mode
  sectionText.value = DOMPurify.sanitize(editContent.value)
  isEditing.value = false
  emitEditState()

  try {
    // Then try to save to the backend
    await updateSectionText(documentID, editContent.value, props.section)

    // Update parent component after successful save
    emit('update:editText', editContent.value)

    // Show success toast
    toast({
      variant: 'success',
      title: 'Success',
      description: 'Section text has been updated.'
    })
  } catch (error) {
    console.error('Error saving changes:', error)

    // Revert local state on error
    sectionText.value = props.editText

    // Show error toast
    toast({
      title: 'Error',
      description: 'Failed to update section text. Please try again.',
      variant: 'destructive'
    })
  }
}

const textChanged = computed(() => editContent.value === props.editText)

const handleDialogUpdate = (isOpen: boolean) => {
  isEditing.value = isOpen
  if (!isOpen) {
    editContent.value = props.editText
  }
}

const togglePreview = async () => {
  // Update local state first
  const newPreviewState = !previewState.value
  previewState.value = newPreviewState

  // Notify parent component
  emit('update:previewState', newPreviewState)

  try {
    // Then try to save to the backend
    await updateSectionDisplay(documentID, newPreviewState, props.section)

    // Show success toast
    toast({
      variant: 'success',
      title: newPreviewState
        ? 'Section visible for preview'
        : 'Section hidden for preview'
    })
  } catch (error) {
    console.error('Error toggling preview:', error)

    // Show error toast
    toast({
      title: 'Error',
      description: 'Failed to update section display. Please try again.',
      variant: 'destructive'
    })
  }
}

watch(
  () => editContent.value,
  () => {
    if (!isEditing.value) return
    emitEditState()
  }
)

// Watch for changes to the editText prop
watch(
  () => props.editText,
  (newText) => {
    if (!isEditing.value) {
      sectionText.value = newText
    }
  }
)

const discardEditsHandler = (payload: any) => {
  if (payload?.documentId && payload.documentId !== documentID) return
  if (!isEditing.value) return
  confirmCancel()
}

const requestDiscardEditsHandler = (payload: any) => {
  if (!payload?.documentId || payload.documentId !== documentID) return
  if (payload?.reason !== 'preview') return
  if (!isEditing.value) return

  // If there are no changes, discard immediately without prompting.
  if (editContent.value === props.editText) {
    confirmCancel()
    eventbus.emit('document:discard-section-edits-confirmed', {
      documentId: documentID,
      section: props.section,
      reason: 'preview'
    })
    return
  }

  showCancelDialog.value = true
}

onMounted(() => {
  eventbus.on('document:discard-section-edits', discardEditsHandler)
  eventbus.on('document:request-discard-section-edits', requestDiscardEditsHandler)
})

onUnmounted(() => {
  eventbus.off('document:discard-section-edits', discardEditsHandler)
  eventbus.off('document:request-discard-section-edits', requestDiscardEditsHandler)
})
</script>

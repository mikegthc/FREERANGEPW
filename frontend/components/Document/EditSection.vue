<template>
  <div>
    <div
      class="border border-dashed rounded-md"
      :class="{ 'border-0': mode === 'preview' }"
      v-if="!isEditing">
      <div
        class="flex justify-between items-center border-b border-dashed p-2"
        v-if="mode === 'edit'">
        <div class="uppercase text-xs color-icon-muted">
          {{ sectionTitle }}
        </div>
        <div class="flex gap-1">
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
          <Button
            v-if="previewState"
            :variant="'ghost'"
            class="p-1 h-6"
            aria-label="Edit section">
            <LucideSquarePen
              :stroke-width="1"
              :size="16"
              @click="startEditing" />
          </Button>
        </div>
      </div>

      <div
        class="p-4 text-sm"
        v-if="previewState">
        <MarkdownViewer :markdown="sectionText" />
      </div>
    </div>
    <div
      class="relative"
      v-else>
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
  </div>
</template>

<script lang="ts" setup>
import { LucideEye, LucideEyeOff, LucideSquarePen } from 'lucide-vue-next'
import { useToast } from '../ui/toast'
import { useDocumentStore } from '~/store/document'
import MarkdownViewer from '../MarkdownViewer.vue'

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

const previewState = ref(props.previewState)

const route = useRoute()
const documentID = <string>route.params.id

const startEditing = () => {
  editContent.value = sectionText.value
  isEditing.value = true
}

const cancelEdit = () => {
  editContent.value = props.editText
  isEditing.value = false
}

const saveChanges = async () => {
  try {
    const success = await updateSectionText(
      documentID,
      editContent.value,
      props.section
    )
    if (success) {
      emit('update:editText', editContent.value)
      isEditing.value = false // Close the dialog
      sectionText.value = editContent.value
      toast({
        title: 'Success',
        description: 'Section text has been updated.'
      })
    } else {
      toast({
        title: 'Error',
        description: 'Failed to update section text. Please try again.',
        variant: 'destructive'
      })
    }
  } catch (error) {
    console.error('Error saving changes:', error)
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
  previewState.value = !previewState.value

  try {
    emit('update:previewState', previewState.value)
    const success = await updateSectionDisplay(
      documentID,
      previewState.value,
      props.section
    )
    toast({
      title: previewState.value
        ? 'Section visible for preview'
        : 'Section hidden for preview'
    })

    emit('update:previewState', previewState.value)
  } catch (error) {
    previewState.value = !previewState.value
    toast({
      variant: 'destructive',
      title: 'Server error'
    })
  }
}
</script>

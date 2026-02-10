<template>
  <div class="flex flex-col self-stretch items-center justify-center">
    <div class="flex max-w-[932px] w-full p-6 flex-col items-start border-b">
      <div
        class="group flex p-3 items-start gap-4 self-stretch hover:color-bg-elevated transition-colors duration-200">
        <div
          class="flex w-24 min-h-7 flex-col justify-center items-start text-sm color-text-muted">
          Title
        </div>
        <div class="min-h-7 flex-1 flex gap-2 relative">
          <div class="flex-1">
            <textarea
              type="text"
              class="flex w-full rounded-md border-input bg-transparent text-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50 flex-1 border-0 shadow-none focus-visible:ring-0 p-1 resize-none min-h-[1.5rem] overflow-hidden"
              v-model="title"
              data-field="title"
              ref="titleTextarea"
              rows="1"
              aria-label="Meta Title"
              @input="autoResizeTextarea" />
            <!-- AI Bubble Menu for Title -->
            <DocumentAITextareaBubble
              :showBubble="showTitleBubble"
              :bubblePosition="titleBubblePosition"
              :showResult="showTitleResult"
              :replacementResult="titleReplacementResult"
              :replaceInputEnabled="replaceInputEnabled"
              :errorMessage="titleErrorMessage"
              :resultStep="titleResultStep"
              :isFallback="titleIsFallback"
              @rewrite="handleAIRewrite($event, 'title')"
              @replace="handleReplace($event, 'title')"
              @discard="handleDiscard('title')"
              @tryagain="handleTryAgain('title')"
              @customPrompt="handleCustomPrompt($event, 'title')"
              @inputFocus="setSelectionState"
              @inputFocusOut="restoreEditorState"
              @close="handleBubbleClose('title')" />
          </div>
          <Button
            variant="outline"
            size="sm"
            class="shrink-0 h-8 w-8 p-0 opacity-0 group-hover:opacity-100 transition-opacity duration-200"
            aria-label="AI Button for Title"
            @click.stop="handleAIButtonClick('title')">
            <LucideSparkles
              :size="16"
              :stroke-width="2"
              class="text-purple-600" />
          </Button>
        </div>
      </div>
      <div
        class="group flex p-3 items-start gap-4 self-stretch hover:color-bg-elevated transition-colors duration-200">
        <div
          class="flex w-24 min-h-7 flex-col justify-center items-start text-sm color-text-muted">
          Description
        </div>
        <div class="min-h-7 flex-1 flex">
          <div class="flex-1">
            <textarea
              type="text"
              class="flex w-full rounded-md border-input bg-transparent text-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50 flex-1 border-0 shadow-none focus-visible:ring-0 p-1 resize-none min-h-[1.5rem] overflow-hidden"
              v-model="description"
              data-field="description"
              ref="descriptionTextarea"
              rows="1"
              aria-label="Meta Description"
              @input="autoResizeTextarea" />
            <!-- AI Bubble Menu for Description -->
            <DocumentAITextareaBubble
              :showBubble="showDescriptionBubble"
              :bubblePosition="descriptionBubblePosition"
              :showResult="showDescriptionResult"
              :replacementResult="descriptionReplacementResult"
              :replaceInputEnabled="replaceInputEnabled"
              :errorMessage="descriptionErrorMessage"
              :resultStep="descriptionResultStep"
              :isFallback="descriptionIsFallback"
              @rewrite="handleAIRewrite($event, 'description')"
              @replace="handleReplace($event, 'description')"
              @discard="handleDiscard('description')"
              @tryagain="handleTryAgain('description')"
              @customPrompt="handleCustomPrompt($event, 'description')"
              @inputFocus="setSelectionState"
              @inputFocusOut="restoreEditorState"
              @close="handleBubbleClose('description')" />
          </div>

          <!-- AI Button for Description -->
          <Button
            variant="outline"
            size="sm"
            class="shrink-0 h-8 w-8 p-0 opacity-0 group-hover:opacity-100 transition-opacity duration-200"
            aria-label="AI Button for Description"
            @click.stop="handleAIButtonClick('description')">
            <LucideSparkles
              :size="16"
              :stroke-width="2"
              class="text-purple-600" />
          </Button>
        </div>
      </div>
    </div>
  </div>

  <!-- Confirm close dialog for AI result bubbles -->
  <Dialog v-model:open="isConfirmCloseDialogOpen">
    <DialogContent class="max-w-sm ai-result-confirm-dialog">
      <div class="flex flex-col items-center">
        <LucideTriangleAlert
          :size="48"
          class="color-icon-warning" />
      </div>
      <div class="text-center">
        Do you want to cancel the AI response or continue?
      </div>
      <div class="flex flex-col gap-2">
        <Button
          :variant="'outline'"
          @click="handleConfirmContinue">
          Continue
        </Button>
        <Button
          :variant="'secondary'"
          @click="handleConfirmDiscard">
          Discard
        </Button>
      </div>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import { useContentStore } from '~/store/content'
import { useSeoStructureStore } from '~/store/seoStructure'
import { DocumentService } from '~/services/documentService'
import { useToast } from '~/components/ui/toast'
import { LucideSparkles, LucideTriangleAlert } from 'lucide-vue-next'
import { streamSSE } from '~/utils/streaming'
import { useAutoResizeTextarea } from '~/composables/useAutoResizeTextarea'
import type { ContentMetadata } from '~/types/content'

const { toast } = useToast()

const title = ref('')
const description = ref('')

const contentStore = useContentStore()
const seoStructureStore = useSeoStructureStore()
const replaceInputEnabled = ref(false)

// AI Bubble Menu state
const showTitleBubble = ref(false)
const showDescriptionBubble = ref(false)
const titleBubblePosition = ref({ top: '0px', left: '0px' })
const descriptionBubblePosition = ref({ top: '0px', left: '0px' })

// AI Result state
const showTitleResult = ref(false)
const showDescriptionResult = ref(false)
const titleReplacementResult = ref('')
const descriptionReplacementResult = ref('')
const titleErrorMessage = ref('')
const descriptionErrorMessage = ref('')
const titleResultStep = ref(0)
const descriptionResultStep = ref(0)
const titleIsFallback = ref(false)
const descriptionIsFallback = ref(false)
const lastRewritePayload = ref<any>(null)

// Textarea refs
const titleTextarea = ref<HTMLTextAreaElement>()
const descriptionTextarea = ref<HTMLTextAreaElement>()

// Confirm dialog state for closing AI result bubbles
const isConfirmCloseDialogOpen = ref(false)
const confirmField = ref<'title' | 'description' | null>(null)

// Auto-resize composable
const { autoResizeTextarea, resizeAllTextareas } = useAutoResizeTextarea([
  titleTextarea,
  descriptionTextarea
])

// Selection state for AI operations
const currentSelection = ref('')
const currentField = ref<'title' | 'description'>('title')

const props = defineProps<{
  metadata: ContentMetadata
}>()

// Flag to prevent watchers from firing during initial load
const isInitialLoad = ref(true)

onMounted(() => {
  if (props.metadata) {
    title.value = props.metadata.title || ''
    description.value = props.metadata.description || ''
  }
  // Mark initial load as complete after setting values and resize textareas
  nextTick(() => {
    console.log('initial load complete')
    isInitialLoad.value = false
    // Resize textareas after initial content is loaded with a timeout to ensure DOM is ready
    setTimeout(() => {
      resizeAllTextareas()
    }, 100)
  })
})

// Auto-save functionality with debouncing
let saveTimeout: NodeJS.Timeout | null = null

const saveMetadata = async () => {
  if (!contentStore.document?.id) return

  try {
    await DocumentService.updateContentMetadata(contentStore.document.id, {
      title: title.value,
      description: description.value
    })
    contentStore.contentMetadata = {
      title: title.value,
      description: description.value
    }
    // Recalculate meta title and meta description calculations
    seoStructureStore.calculateMetaLengths()
    seoStructureStore.calculateTitleIssues()
    seoStructureStore.calculateMetaDescriptionIssues()
  } catch (error) {
    console.error('Failed to save metadata:', error)
  }
}

const debouncedSave = () => {
  // Skip saving during initial load
  if (isInitialLoad.value) return

  if (saveTimeout) {
    clearTimeout(saveTimeout)
  }
  saveTimeout = setTimeout(saveMetadata, 1000) // Save after 1 second of inactivity
}

// Watch for changes in title and description
watch([title, description], debouncedSave, { deep: true })

// Watch for content changes to trigger auto-resize
watch([title, description], () => {
  // Skip auto-resize during initial load
  if (isInitialLoad.value) return
  nextTick(() => {
    resizeAllTextareas()
  })
})

// Watch for metadata prop changes to resize when content is updated externally
watch(
  () => props.metadata,
  (newMetadata) => {
    if (newMetadata) {
      title.value = newMetadata.title || ''
      description.value = newMetadata.description || ''
      // Resize after content is updated
      nextTick(() => {
        resizeAllTextareas()
      })
    }
  },
  { deep: true }
)

// Handle AI button clicks
const resetBubbleState = (field: 'title' | 'description') => {
  if (field === 'title') {
    showTitleBubble.value = false
    showTitleResult.value = false
    titleReplacementResult.value = ''
  } else {
    showDescriptionBubble.value = false
    showDescriptionResult.value = false
    descriptionReplacementResult.value = ''
  }
}

const handleAIButtonClick = (field: 'title' | 'description') => {
  const textarea =
    field === 'title' ? titleTextarea.value : descriptionTextarea.value

  if (!textarea) {
    return
  }

  // Get the current text content with proper null checking
  currentField.value = field

  // Calculate bubble position relative to the button
  nextTick(() => {
    try {
      // Try different ways to get the DOM element
      let textareaElement: HTMLElement = textarea

      // If it's a Vue component, get the DOM element
      if ((textarea as any).$el) {
        textareaElement = (textarea as any).$el
      } else {
        // It's already a DOM element or try to find it
        try {
          textareaElement.getBoundingClientRect()
          // If we get here, it's a valid DOM element
        } catch {
          // Try to find the actual textarea element
          const element = document.querySelector(
            `textarea[data-field="${field}"]`
          ) as HTMLElement
          if (element) {
            textareaElement = element
          }
        }
      }

      const rect = textareaElement.getBoundingClientRect()
      const position = {
        top: `${rect.top - 10}px`,
        left: `${rect.right + 10}px`
      }

      if (field === 'title') {
        showTitleBubble.value = true
        titleBubblePosition.value = position
        showDescriptionBubble.value = false
      } else {
        showDescriptionBubble.value = true
        descriptionBubblePosition.value = position
        showTitleBubble.value = false
      }
    } catch (error) {
      console.error('Error getting textarea position:', error)
      // Fallback to a default position
      const position = {
        top: '100px',
        left: '200px'
      }

      if (field === 'title') {
        showTitleBubble.value = true
        titleBubblePosition.value = position
        showDescriptionBubble.value = false
      } else {
        showDescriptionBubble.value = true
        descriptionBubblePosition.value = position
        showTitleBubble.value = false
      }
    }
  })
}

// Handle AI rewrite requests
const handleAIRewrite = async (
  options: any,
  field: 'title' | 'description'
) => {
  if (!contentStore.document?.id) {
    toast({
      title: 'Error',
      description: 'No document selected',
      variant: 'destructive'
    })
    return
  }

  try {
    const payload = {
      selected_metadata: field === 'title' ? 'title' : 'description',
      selection: field === 'title' ? title.value : description.value,
      operation: options.operation || 'custom',
      prompt: options.prompt || '',
      keywords: options.keywords || []
    }

    // Store the payload for retry functionality
    lastRewritePayload.value = payload

    // Reset result state
    if (field === 'title') {
      showTitleResult.value = true
      titleReplacementResult.value = ''
      titleErrorMessage.value = ''
      titleResultStep.value = 1
      titleIsFallback.value = false
    } else {
      showDescriptionResult.value = true
      descriptionReplacementResult.value = ''
      descriptionErrorMessage.value = ''
      descriptionResultStep.value = 1
      descriptionIsFallback.value = false
    }

    replaceInputEnabled.value = false

    const events = {
      onDelta: (chunk: string) => {
        // Handle streaming chunks - accumulate the result
        if (field === 'title') {
          titleReplacementResult.value += chunk
          showTitleResult.value = true
        } else {
          descriptionReplacementResult.value += chunk
          showDescriptionResult.value = true
        }
      },
      onSegmentDone: () => {
        // Step 2/2: validation in progress
        if (field === 'title') {
          titleResultStep.value = 2
        } else {
          descriptionResultStep.value = 2
        }
      },
      /*onValidationReport: (report: any) => {
        const accepted = report?.accepted
        const details = report?.details || 'Validation failed'

        if (!accepted) {
          if (field === 'title') {
            titleErrorMessage.value = details
            titleResultStep.value = 3
          } else {
            descriptionErrorMessage.value = details
            descriptionResultStep.value = 3
          }
        }
      },*/
      onDone: () => {},
      onFinal: (result: any) => {
        if (field === 'title') {
          titleReplacementResult.value = result.replacement || ''
          // clear error if validation passed
          titleErrorMessage.value = ''
          showTitleResult.value = true
          titleResultStep.value = 0
          titleIsFallback.value = !!result.is_fallback
          if (titleIsFallback.value) {
            titleErrorMessage.value =
              result.report.details || 'Validation failed'
            titleResultStep.value = 3
          } else {
            titleErrorMessage.value = ''
            titleResultStep.value = 0
          }
        } else {
          descriptionReplacementResult.value = result.replacement || ''
          descriptionErrorMessage.value = ''
          showDescriptionResult.value = true
          descriptionResultStep.value = 0
          descriptionIsFallback.value = !!result.is_fallback
          if (descriptionIsFallback.value) {
            descriptionErrorMessage.value =
              result.report.details || 'Validation failed'
            descriptionResultStep.value = 3
          } else {
            descriptionErrorMessage.value = ''
            descriptionResultStep.value = 0
          }
        }
        replaceInputEnabled.value = true
      },
      onNoOp: (result: any) => {
        // if backend sends a reason, surface it similarly to AIResultMenu
        const reason = (result && (result as any).reason) || ''
        if (reason) {
          if (field === 'title') {
            titleErrorMessage.value = reason
            titleResultStep.value = 3
          } else {
            descriptionErrorMessage.value = reason
            descriptionResultStep.value = 3
          }
        }
        replaceInputEnabled.value = true
      },
      onError: (error: Error) => {
        console.error('AI rewrite error:', error)
        toast({
          title: 'Error',
          description: 'Failed to rewrite content',
          variant: 'destructive'
        })
      }
    }

    await DocumentService.rewriteContentMetadata(
      contentStore.document.id,
      payload,
      events
    )
  } catch (error) {
    toast({
      title: 'Error',
      description: 'Failed to rewrite content',
      variant: 'destructive'
    })
  }
}

// Helper function to replace text in a way that creates undoable history
const replaceTextWithUndo = (
  textarea: HTMLTextAreaElement | undefined,
  newText: string
) => {
  if (!textarea) return

  // Focus the textarea first
  textarea.focus()

  // Select all text
  textarea.setSelectionRange(0, textarea.value.length)

  // Insert the text using execCommand (creates undoable history)
  // This is the most reliable way to create undoable history in textareas
  // execCommand automatically triggers input events that Vue's v-model will pick up
  const success = document.execCommand('insertText', false, newText)

  // Fallback: if execCommand fails, manually update and dispatch event
  // (though this won't create undoable history)
  if (!success) {
    textarea.value = newText
    textarea.dispatchEvent(new Event('input', { bubbles: true }))
  }
}

// Handle result bubble menu actions
const handleReplace = (result: string, field: 'title' | 'description') => {
  const textarea =
    field === 'title' ? titleTextarea.value : descriptionTextarea.value

  replaceTextWithUndo(textarea, result)

  if (field === 'title') {
    showTitleResult.value = false
    showTitleBubble.value = false
  } else {
    showDescriptionResult.value = false
    showDescriptionBubble.value = false
  }
  // Resize textareas after content is replaced
  nextTick(() => {
    resizeAllTextareas()
  })
}

const handleDiscard = (field: 'title' | 'description') => {
  if (field === 'title') {
    showTitleResult.value = false
    showTitleBubble.value = false
    titleErrorMessage.value = ''
  } else {
    showDescriptionResult.value = false
    showDescriptionBubble.value = false
    descriptionErrorMessage.value = ''
  }
}

const handleBubbleClose = (field: 'title' | 'description') => {
  // If result is open for this field, show confirm dialog instead of closing immediately
  if (
    (field === 'title' && showTitleResult.value) ||
    (field === 'description' && showDescriptionResult.value)
  ) {
    confirmField.value = field
    isConfirmCloseDialogOpen.value = true
    return
  }

  resetBubbleState(field)
}

const handleTryAgain = (field: 'title' | 'description') => {
  if (lastRewritePayload.value) {
    handleAIRewrite(lastRewritePayload.value, field)
  }
}

const handleCustomPrompt = (prompt: string, field: 'title' | 'description') => {
  const options = {
    operation: 'custom',
    prompt: prompt
  }
  handleAIRewrite(options, field)
}

// Selection state management (for compatibility with AI bubble menu)
const setSelectionState = () => {
  // Implementation for maintaining selection state
}

const restoreEditorState = () => {
  // Implementation for restoring editor state
}

// Hide bubble menus when clicking outside
onMounted(() => {
  const handleClickOutside = (event: MouseEvent) => {
    const target = event.target as HTMLElement

    // If confirm dialog is open, allow clicks inside it to work normally
    if (isConfirmCloseDialogOpen.value) {
      const inConfirmDialog = target.closest('.ai-result-confirm-dialog')
      if (inConfirmDialog) {
        // Let dialog buttons handle the click; don't close bubbles here
        return
      }
    }

    // Check if the click is inside any bubble menu
    const bubbleMenus = document.querySelectorAll('.ai-bubble-menu')
    let clickedInsideBubble = false

    bubbleMenus.forEach((menu) => {
      if (menu.contains(target)) {
        clickedInsideBubble = true
      }
    })

    // Check if the click is directly on an AI button or its children
    const clickedButton = target.closest('button')
    const isAIButton =
      clickedButton &&
      (clickedButton.querySelector('.lucide-sparkles') !== null ||
        target.classList.contains('lucide-sparkles') ||
        target.closest('.lucide-sparkles'))

    // Check if clicking on textarea elements (to allow text selection)
    const isTextarea =
      target.tagName === 'TEXTAREA' || target.closest('textarea')

    // Only hide if clicking outside bubble menus, not on AI buttons, and not on textareas
    if (!clickedInsideBubble && !isAIButton && !isTextarea) {
      // If any AI result is currently visible, open confirm dialog instead of closing immediately
      if (
        !isConfirmCloseDialogOpen.value &&
        (showTitleResult.value || showDescriptionResult.value)
      ) {
        // Prefer the field whose result is currently shown
        if (showTitleResult.value) {
          confirmField.value = 'title'
        } else if (showDescriptionResult.value) {
          confirmField.value = 'description'
        }

        // Prevent the click from propagating further (to avoid other UI reacting)
        event.preventDefault()
        event.stopImmediatePropagation()

        isConfirmCloseDialogOpen.value = true
        return
      }

      // No active result – behave as before
      resetBubbleState('title')
      resetBubbleState('description')
    }
  }

  // Use capture phase to catch events before they're stopped
  document.addEventListener('click', handleClickOutside, true)

  // Cleanup on unmount
  onUnmounted(() => {
    document.removeEventListener('click', handleClickOutside, true)
  })
})

// Confirm dialog actions
const handleConfirmContinue = () => {
  console.log('handleConfirmContinue')
  isConfirmCloseDialogOpen.value = false
  confirmField.value = null
}

const handleConfirmDiscard = () => {
  console.log('handleConfirmDiscard')
  if (confirmField.value) {
    resetBubbleState(confirmField.value)
  }
  isConfirmCloseDialogOpen.value = false
  confirmField.value = null
}
</script>

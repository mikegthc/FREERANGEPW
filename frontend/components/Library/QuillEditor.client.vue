<template>
  <div class="quill-editor-container">
    <div ref="quillEditor"></div>
  </div>
</template>

<script setup lang="ts">
import Quill from 'quill'
import { marked } from 'marked'
import TurndownService from 'turndown'

const props = defineProps({
  modelValue: {
    type: String,
    default: ''
  },
  maxCharacters: {
    type: Number,
    default: 5000
  }
})

const turndown = new TurndownService({
  headingStyle: 'atx',
  codeBlockStyle: 'fenced'
})

const emit = defineEmits(['update:modelValue', 'editor-ready'])

const quillEditor = ref<HTMLElement | null>(null)
const editor = ref<any>(null)
const charCount = ref(0)
const isOverLimit = ref(false)

const toolbarOptions = [
  ['bold', 'italic', 'underline'],
  [{ list: 'ordered' }, { list: 'bullet' }]
]

onMounted(async () => {
  if (!quillEditor.value) return
  await import('quill/dist/quill.snow.css')

  editor.value = new Quill(quillEditor.value, {
    modules: {
      toolbar: toolbarOptions
    },
    theme: 'snow',
    placeholder: 'Start writing...'
  })

  // Add accessibility attributes to the editor
  const editorElement = editor.value.root
  editorElement.setAttribute('role', 'textbox')
  editorElement.setAttribute('aria-label', 'Rich text editor')
  editorElement.setAttribute('aria-multiline', 'true')
  editorElement.setAttribute('tabindex', '0')

  const toolbarModule = editor.value.getModule('toolbar')
  const toolbarContainer: HTMLElement | null = toolbarModule?.container ?? null

  if (toolbarContainer) {
    // Add accessibility attributes to toolbar
    toolbarContainer.setAttribute('role', 'toolbar')
    toolbarContainer.setAttribute('aria-label', 'Text formatting toolbar')

    // add titles / tooltips and ARIA labels
    const buttons = toolbarContainer.querySelectorAll('button')
    buttons.forEach((btn) => {
      const el = btn as HTMLButtonElement

      // Add ARIA labels for screen readers
      if (el.classList.contains('ql-bold')) {
        el.title = 'Bold (Ctrl + B)'
        el.setAttribute('aria-label', 'Bold text')
      }
      if (el.classList.contains('ql-italic')) {
        el.title = 'Italic (Ctrl + I)'
        el.setAttribute('aria-label', 'Italic text')
      }
      if (el.classList.contains('ql-underline')) {
        el.title = 'Underline (Ctrl + U)'
        el.setAttribute('aria-label', 'Underline text')
      }

      if (el.classList.contains('ql-list')) {
        // value might be a string on attribute 'value'
        const val = el.getAttribute('value')
        if (val === 'ordered') {
          el.title = 'Numbered list'
          el.setAttribute('aria-label', 'Create numbered list')
        } else if (val === 'bullet') {
          el.title = 'Bulleted list'
          el.setAttribute('aria-label', 'Create bulleted list')
        }
      }
    })
  } else {
    // fallback: query the editor container (shouldn't be needed normally)
    const fallbackToolbar = quillEditor.value.querySelector('.ql-toolbar')
    if (fallbackToolbar) {
      fallbackToolbar.setAttribute('role', 'toolbar')
      fallbackToolbar.setAttribute('aria-label', 'Text formatting toolbar')
      ;(
        fallbackToolbar.querySelectorAll(
          'button'
        ) as NodeListOf<HTMLButtonElement>
      ).forEach((b) => {
        if (b.classList.contains('ql-bold')) {
          b.title = 'Bold (Ctrl + B)'
          b.setAttribute('aria-label', 'Bold text')
        }
        if (b.classList.contains('ql-italic')) {
          b.title = 'Italic (Ctrl + I)'
          b.setAttribute('aria-label', 'Italic text')
        }
        if (b.classList.contains('ql-underline')) {
          b.title = 'Underline (Ctrl + U)'
          b.setAttribute('aria-label', 'Underline text')
        }
      })
    }
  }

  // Set initial content
  editor.value.root.innerHTML = marked.parse(props.modelValue)

  // Handle content changes
  editor.value.on('text-change', () => {
    const content = turndown.turndown(editor.value.root.innerHTML)
    charCount.value = editor.value.getText().length - 1 // Subtract 1 to account for trailing newline
    isOverLimit.value = charCount.value > props.maxCharacters

    // Update ARIA live region for character count
    editorElement.setAttribute('aria-describedby', 'char-count')
    editorElement.setAttribute(
      'aria-invalid',
      isOverLimit.value ? 'true' : 'false'
    )

    emit('update:modelValue', turndown.turndown(editor.value.root.innerHTML))
  })

  emit('editor-ready', editor.value)
})

defineExpose({
  editor,
  isOverLimit
})
</script>

<style lang="scss">
.quill-editor-container {
  @apply border border-blue-500 rounded-xl;

  .ql-toolbar.ql-snow {
    @apply border-0 border-b bg-white rounded-xl;

    // Focus management for toolbar buttons
    button {
      &:focus {
        @apply outline-none ring-2 ring-blue-500 ring-opacity-50;
      }

      &:hover {
        @apply bg-gray-100;
      }

      &:active {
        @apply bg-gray-200;
      }
    }
  }

  // Focus management for editor
  .ql-editor {
    &:focus {
      @apply outline-none ring-2 ring-blue-500 ring-opacity-50;
    }
  }
}

.ql-container {
  @apply rounded-b-md min-h-[200px];
}

.ql-editor {
  @apply w-full max-w-none;
  @apply text-sm leading-relaxed;
}

.ql-editor h1 {
  @apply text-2xl font-bold mb-4;
}

.ql-editor h2 {
  @apply text-xl font-bold mb-3;
}

.ql-editor h3 {
  @apply text-lg font-bold mb-2;
}

.ql-editor p {
  @apply mb-4;
}

.ql-editor ul {
  @apply list-disc pl-5 mb-4;
}

.ql-editor ol {
  @apply list-decimal pl-5 mb-4;
}

.ql-editor li {
  @apply mb-1;
}
</style>

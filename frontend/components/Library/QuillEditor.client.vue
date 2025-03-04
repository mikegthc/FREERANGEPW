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

  // Set initial content
  editor.value.root.innerHTML = marked.parse(props.modelValue)

  // Handle content changes
  editor.value.on('text-change', (e) => {
    const content = turndown.turndown(editor.value.root.innerHTML)
    charCount.value = editor.value.getText().length - 1 // Subtract 1 to account for trailing newline
    isOverLimit.value = charCount.value > props.maxCharacters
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

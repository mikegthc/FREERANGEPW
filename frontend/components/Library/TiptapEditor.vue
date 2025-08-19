<template>
  <div class="editor-container">
    <LibraryTiptapMenu
      v-if="editor"
      :editor="editor" />
    <LibraryTiptapBubbleMenu
      :editor="editor"
      v-if="editor"></LibraryTiptapBubbleMenu>
    <EditorContent :editor="editor" />
    <div
      v-if="showMarkdownPreview"
      class="markdown-preview">
      <h3>Markdown Preview</h3>
      <pre>{{ markdownContent }}</pre>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { Editor, EditorContent } from '@tiptap/vue-3'
import StarterKit from '@tiptap/starter-kit'
import { Underline } from '@tiptap/extension-underline'

import { toHTML, toMarkdown } from '~/utils/markdown'
import Link from '@tiptap/extension-link'

interface Props {
  modelValue: string
  showMarkdownPreview?: boolean
}

interface Emits {
  (e: 'update:modelValue', value: string): void
}

const props = withDefaults(defineProps<Props>(), {
  modelValue: '',
  showMarkdownPreview: false
})

const emit = defineEmits<Emits>()

const editor = ref<Editor | null>(null)
const isReady = ref(false)

const markdownContent = computed(() => {
  if (!editor.value || !isReady.value) return ''
  return toMarkdown(editor.value.getHTML())
})

// Initialize editor
onMounted(() => {
  editor.value = new Editor({
    content: toHTML(props.modelValue),
    extensions: [
      StarterKit.configure({
        heading: {
          levels: [1, 2, 3]
        }
      }),
      Underline,
      Link
      // Add other extensions here
    ],
    onUpdate: () => {
      if (editor.value) {
        const markdown = toMarkdown(editor.value.getHTML())
        emit('update:modelValue', markdown)
      }
    },
    onCreate: () => {
      isReady.value = true
    }
  })
})

// Watch for external modelValue changes
watch(
  () => props.modelValue,
  (newValue) => {
    if (!editor.value || !isReady.value) return

    const currentMarkdown = toMarkdown(editor.value.getHTML())
    if (newValue !== currentMarkdown) {
      editor.value.commands.setContent(toHTML(newValue), false)
    }
  }
)

// Cleanup
onBeforeUnmount(() => {
  if (editor.value) {
    editor.value.destroy()
  }
})
</script>

<style>
.editor-container {
  border: 1px solid #e2e8f0;
  border-radius: 0.375rem;
  padding: 0;
}

.editor-container .tiptap {
  min-height: 200px;
  outline: none;
  margin-bottom: 1rem;
  padding: 1rem;
  border: none;
}

.editor-container .tiptap.ProseMirror {
  outline-color: transparent;
}

.editor-container .markdown-preview {
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  border-radius: 0.375rem;
  padding: 1rem;
  margin-top: 1rem;
}
</style>

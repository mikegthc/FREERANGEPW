<template>
  <div class="editor-container">
    <LibraryTiptapExtensionsMenu
      v-if="editor"
      :editor="(editor as Editor)" />
    <LibraryTiptapExtensionsBubbleMenu
      :editor="(editor as Editor)"
      v-if="editor" />
    <EditorContent :editor="(editor as Editor)" />
  </div>
</template>

<script setup lang="ts">
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { Editor, EditorContent } from '@tiptap/vue-3'
import StarterKit from '@tiptap/starter-kit'
import { Underline } from '@tiptap/extension-underline'

import { toHTML, toMarkdown } from '~/utils/markdown'
import Link from '@tiptap/extension-link'
import type { ContentBlock } from '~/types/content'
import {
  CustomBlock,
  PreventRootBlockDelete
} from './TiptapExtensions/CustomExtensions'

interface Props {
  content: ContentBlock[]
}

const props = defineProps<Props>()

const editor = ref<Editor | null>(null)
const isReady = ref(false)

// Initialize editor
onMounted(() => {
  const tiptapDoc = convertJsonToTiptap(props.content)

  editor.value = new Editor({
    extensions: [StarterKit, CustomBlock, PreventRootBlockDelete],
    content: tiptapDoc
  })
})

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

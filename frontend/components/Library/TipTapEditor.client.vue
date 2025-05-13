<template>
  <div>
    <EditorContent :editor="editor" />
  </div>
</template>

<script setup lang="ts">
import { Editor, EditorContent } from '@tiptap/vue-3'
import StarterKit from '@tiptap/starter-kit'

let editor = ref<undefined | Editor>(undefined)

onMounted(() => {
  editor.value = new Editor({
    content: '<p>Im running Tiptap with Vue.js. 🎉</p>',
    extensions: [StarterKit]
  })
})

onBeforeUnmount(() => {
  if (editor.value != undefined) {
    editor.value.destroy()
  }
})
</script>

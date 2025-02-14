<template>
  <div>
    <ClientOnly>
      <ckeditor
        :editor="editor"
        v-model="model"
        :config="editorConfig"
        @update:model-value="updateModel"
        @ready="emit('ready')"
        ref="ck"></ckeditor>

      <div
        class="text-xs"
        :class="{ 'color-text-error': maxCharactersExceed }">
        <!-- Characters: {{ charCount }} / {{ maxCharacters }} -->
      </div>
    </ClientOnly>
  </div>
</template>

<script setup lang="ts">
import {
  ClassicEditor,
  Bold,
  Essentials,
  Italic,
  Underline,
  Paragraph,
  Undo,
  List,
  Heading,
  Markdown,
  WordCount
} from 'ckeditor5'
import 'ckeditor5/ckeditor5.css'

const editor = ClassicEditor
const ck = ref()
const charCount = ref(0)
const maxCharacters = 5000
const maxCharactersExceed = ref(false)

const model = defineModel<string>()

const editorConfig = {
  plugins: [
    Bold,
    Essentials,
    Underline,
    Italic,
    Paragraph,
    Undo,
    Markdown,
    List,
    Heading,
    WordCount
  ],
  toolbar: ['bold', 'italic', '|', 'bulletedList', 'numberedList'],
  wordCount: {
    onUpdate: (stats: { words: number; characters: number }) => {
      charCount.value = stats.characters
      if (stats.characters > maxCharacters) {
        maxCharactersExceed.value = true
      } else {
        maxCharactersExceed.value = false
      }
    }
  }
}

const updateModel = () => {
  emit('update:modelValue', ck.value.instance.getData())
}

const emit = defineEmits(['update:modelValue', 'ready'])

defineExpose({ maxCharactersExceed, ck })
</script>

<style lang="scss">
.ck.ck-editor.ck-rounded-corners {
  @apply border border-solid border-blue-500  rounded-lg overflow-hidden;
  .ck-sticky-panel {
    .ck.ck-sticky-panel__content {
      @apply border-0 h-11;
    }
  }

  .ck.ck-editor__main > .ck-editor__editable,
  .ck.ck-editor__main > .ck-editor__editable.ck-rounded-corners {
    @apply border-0;
  }
}
</style>

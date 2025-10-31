<template>
  <div class="menu-bar flex gap-1 mb-2 flex-wrap p-2 border-b">
    <div
      v-for="(section, j) in menuItems"
      :key="j"
      class="flex gap-1 flex-wrap px-2 border-l first:border-0 h-9">
      <button
        v-for="(item, i) in section"
        :key="i"
        @click="item.action()"
        class="color-text color-bg rounded-sm px-2 py-1 cursor-pointer transition-all duration-200 flex items-center justify-center w-9 h-9 border-0 hover:color-bg-primary-active hover:color-text-invers"
        :class="{
          'color-bg-primary-active color-text-invers': item.isActive?.()
        }"
        :title="item.title">
        <component :is="item.icon"></component>
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, type Component } from 'vue'
import { Editor } from '@tiptap/vue-3'
import {
  LucideBold,
  LucideHeading1,
  LucideHeading2,
  LucideHeading3,
  LucideHeading4,
  LucideItalic,
  LucideList,
  LucideListOrdered,
  LucidePilcrow,
  LucideUndo,
  LucideRedo,
  LucideLink,
  LucideUnlink
} from 'lucide-vue-next'

interface MenuItem {
  icon: Component
  title: string
  action: () => void
  isActive?: () => boolean
}

const props = defineProps<{
  editor: Editor
}>()

const menuItems = computed<MenuItem[][]>(() => [
  [
    {
      icon: LucideUndo,
      title: 'Undo',
      action: () => props.editor.chain().focus().undo().run(),
      isDisabled: () => !props.editor.can().undo()
    },
    {
      icon: LucideRedo,
      title: 'Redo',
      action: () => props.editor.chain().focus().redo().run(),
      isDisabled: () => !props.editor.can().redo()
    }
  ],
  [
    {
      icon: LucideHeading1,
      title: 'Heading 1',
      action: () =>
        props.editor.chain().focus().toggleHeading({ level: 1 }).run(),
      isActive: () => props.editor.isActive('heading', { level: 1 })
    },
    {
      icon: LucideHeading2,
      title: 'Heading 2',
      action: () =>
        props.editor.chain().focus().toggleHeading({ level: 2 }).run(),
      isActive: () => props.editor.isActive('heading', { level: 2 })
    },
    {
      icon: LucideHeading3,
      title: 'Heading 3',
      action: () =>
        props.editor.chain().focus().toggleHeading({ level: 3 }).run(),
      isActive: () => props.editor.isActive('heading', { level: 3 })
    },

    {
      icon: LucidePilcrow,
      title: 'Paragraph',
      action: () => props.editor.chain().focus().setParagraph().run(),
      isActive: () => props.editor.isActive('paragraph')
    }
  ],
  [
    {
      icon: LucideBold,
      title: 'Bold',
      action: () => props.editor.chain().focus().toggleBold().run(),
      isActive: () => props.editor.isActive('bold')
    },
    {
      icon: LucideItalic,
      title: 'Italic',
      action: () => props.editor.chain().focus().toggleItalic().run(),
      isActive: () => props.editor.isActive('italic')
    }
  ],
  [
    {
      icon: LucideList,
      title: 'Bullet List',
      action: () => props.editor.chain().focus().toggleBulletList().run(),
      isActive: () => props.editor.isActive('bulletList')
    },
    {
      icon: LucideListOrdered,
      title: 'Ordered List',
      action: () => props.editor.chain().focus().toggleOrderedList().run(),
      isActive: () => props.editor.isActive('orderedList')
    }
  ],
  [
    {
      icon: LucideLink,
      title: 'Add Link',
      action: () => {
        const url = window.prompt('Enter URL')
        if (url) {
          props.editor.chain().focus().setLink({ href: url }).run()
        }
      },
      isActive: () => props.editor.isActive('link')
    },
    {
      icon: LucideUnlink,
      title: 'Remove Link',
      action: () => props.editor.chain().focus().unsetLink().run(),
      isDisabled: () => !props.editor.isActive('link')
    }
  ]
])
</script>

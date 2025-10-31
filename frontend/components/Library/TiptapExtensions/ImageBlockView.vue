<template>
  <NodeViewWrapper
    class="flex items-center gap-3 image-block"
    data-block-tag-name="image">
    <img
      :src="node.attrs.src"
      :alt="node.attrs.alt || ''"
      class="h-12 w-12 object-cover rounded border" />
    <div class="flex flex-col min-w-0 flex-1">
      <div class="text-sm font-medium truncate">
        {{ node.attrs.name || node.attrs.alt || 'Image' }}
      </div>
      <div class="text-xs text-zinc-500 truncate">
        {{ node.attrs.src }}
      </div>
    </div>
  </NodeViewWrapper>
</template>

<script setup lang="ts">
import { NodeViewWrapper } from '@tiptap/vue-3'
defineProps<{
  node: any
  updateAttributes: (attrs: Record<string, any>) => void
}>()
</script>

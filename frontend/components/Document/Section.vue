<template>
  <section
    :id="id"
    class="scroll-mt-24 print:break-before-all focus:outline-none"
    :aria-labelledby="`Section ${title}`"
    tabindex="-1">
    <div class="flex justify-between">
      <h2
        :id="`${id}-heading`"
        class="flex items-center gap-2 text-lg mb-4">
        <div class="p-3 color-bg rounded-lg border">
          <slot name="icon"></slot>
        </div>
        {{ title }}
      </h2>
      <slot name="button"></slot>
    </div>

    <slot></slot>
  </section>
</template>

<script lang="ts" setup>
const props = defineProps(['title', 'id'])
</script>

<style>
@media print {
  section .title_div {
    page-break-after: avoid;
  }
}
</style>

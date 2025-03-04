<template>
  <section class="scroll-mt-24 print:break-before-all">
    <div class="flex justify-between">
      <div class="flex items-center gap-2 text-lg mb-4">
        <div class="p-3 color-bg rounded-lg border">
          <slot name="icon"></slot>
        </div>
        {{ title }}
      </div>
      <slot name="button"></slot>
    </div>

    <slot></slot>
  </section>
</template>

<script lang="ts" setup>
const props = defineProps(['title'])
</script>

<style>
@media print {
  section .title_div {
    page-break-after: avoid;
  }
}
</style>

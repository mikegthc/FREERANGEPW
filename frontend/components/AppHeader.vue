<template>
  <div
    class="color-bg w-full fixed top-0 left-0 z-10 flex justify-between align-center py-2 px-6 w-100 border-b shadow-sm h-14">
    <div class="flex gap-2 items-center align-center min-w-[300px]">
      <slot name="header_left"></slot>
    </div>
    <div class="flex-1 flex justify-center">
      <div
        id="header_center"
        class="w-full max-w-[300px] flex justify-center items-center">
        <slot name="header_center"></slot>
      </div>
    </div>
    <div class="flex gap-2 items-center min-w-[300px] justify-end">
      <slot name="header_right"></slot>
    </div>
  </div>
</template>

<script setup lang="ts"></script>

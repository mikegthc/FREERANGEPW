<template>
  <header
    role="banner"
    class="color-bg w-full fixed top-0 left-0 z-10 flex justify-between items-center py-2 px-2 sm:px-4 border-b shadow-sm h-14 print:static">
    <div class="flex gap-2 sm:gap-3 items-center flex-shrink min-w-0">
      <slot name="header_mobile_menu"></slot>
      <slot name="header_left"></slot>
    </div>
    <div class="flex-1 flex justify-center min-w-0">
      <div
        id="header_center"
        class="w-full max-w-[300px] flex justify-center items-center">
        <slot name="header_center"></slot>
      </div>
    </div>
    <div class="flex gap-1 sm:gap-2 items-center justify-end flex-shrink-0">
      <slot name="header_right"></slot>
    </div>
  </header>
</template>

<script setup lang="ts"></script>

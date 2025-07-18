<template>
  <div class="container max-w-[96rem] h-screen">
    <div class="p-6">
      <div class="w-full">
        <DocumentIndexDataTable />
      </div>
    </div>
  </div>

  <Teleport
    to="#header_right"
    v-if="isMounted">
    <AppHeaderProfile class="ml-auto" />
  </Teleport>
</template>

<script setup lang="ts">
const isMounted = ref(false)

onMounted(() => {
  isMounted.value = true
})
</script>

<template>
  <div class="flex items-start flex-1 self-stretch bg-white">
    <HomeSidebar />

    <div class="flex flex-col items-start flex-1 self-stretch h-screen">
      <HomeHeader />
      <div class="p-6">
        <div class="w-full">
          <DocumentIndexDataTable />
        </div>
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

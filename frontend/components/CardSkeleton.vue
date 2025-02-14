<template>
  <Card class="p-4">
    <CardContent class="p-4 border rounded-lg">
      <div class="flex flex-col space-y-3">
        <Skeleton
          class="h-2"
          v-for="n in lines"
          :key="n"
          :class="{ 'w-full': lines != n, 'w-1/2': lines === n }" />
      </div>
    </CardContent>
  </Card>
</template>

<script lang="ts" setup>
const props = defineProps<{
  lines: number
}>()
</script>

<style></style>

<template>
  <Table class="color-bg rounded-lg shadow-sm">
    <TableCaption>Loading...</TableCaption>
    <TableHeader>
      <TableRow class="h-14">
        <TableHead class="w-8">Status</TableHead>
        <TableHead class="w-36">Name</TableHead>
        <TableHead class="w-36">Created By</TableHead>
        <TableHead>Tracked URL</TableHead>
        <TableHead class="w-36">Focus Keyword</TableHead>
        <TableHead class="w-36">Page Type</TableHead>
        <TableHead class="w-36">Country</TableHead>
        <TableHead class="w-36">Language</TableHead>
        <TableHead class="w-36">Creation Date</TableHead>
        <TableHead class="w-8"></TableHead>
      </TableRow>
    </TableHeader>
    <TableBody>
      <TableRow
        class="h-14"
        v-for="index in rowCount"
        :key="index">
        <TableCell><Skeleton class="h-2 w-full" /></TableCell>
        <TableCell><Skeleton class="h-2 w-full" /></TableCell>
        <TableCell><Skeleton class="h-2 w-full" /></TableCell>
        <TableCell><Skeleton class="h-2 w-full" /></TableCell>
        <TableCell><Skeleton class="h-2 w-full" /></TableCell>
        <TableCell><Skeleton class="h-2 w-full" /></TableCell>
        <TableCell><Skeleton class="h-2 w-full" /></TableCell>
        <TableCell><Skeleton class="h-2 w-full" /></TableCell>
        <TableCell><Skeleton class="h-2 w-full" /></TableCell>
        <TableCell><Skeleton class="h-2 w-full" /></TableCell>
      </TableRow>
    </TableBody>
  </Table>
</template>

<script lang="ts" setup>
const rowCount = 10
</script>

<style></style>

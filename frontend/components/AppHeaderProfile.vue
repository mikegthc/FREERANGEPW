<template>
  <DropdownMenu>
    <DropdownMenuTrigger
      class="flex items-center justify-between self-stretch gap-2 color-text-muted py-2 px-4">
      <Avatar
        class="color-text-muted"
        :aria-label="`User: ${userData?.name}`">
        <AvatarFallback>{{ userInitials }}</AvatarFallback>
      </Avatar>
      <span class="line-clamp-1">{{ userData?.name }}</span>
      <LucideEllipsisVertical :size="16" />
    </DropdownMenuTrigger>
    <DropdownMenuContent class="w-60">
      <DropdownMenuItem @click="logout">Logout</DropdownMenuItem>
    </DropdownMenuContent>
  </DropdownMenu>
</template>

<script setup lang="ts">
import { LucideEllipsisVertical } from 'lucide-vue-next'

const { $auth } = useNuxtApp()

const { data: userData } = await useFetch('/api/user-data')

const userInitials = getInitials(userData.value?.name ?? '')

const logout = () => {
  try {
    $auth.logout()
    console.log('Logout')
  } catch (error) {
    // Handle logout error
    console.error('Logout failed:', error)
  }
}
</script>

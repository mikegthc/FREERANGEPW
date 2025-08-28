<template>
  <DropdownMenu>
    <DropdownMenuTrigger>
      <Avatar class="color-text-muted">
        <AvatarFallback>{{ userInitials }}</AvatarFallback>
      </Avatar>
    </DropdownMenuTrigger>
    <DropdownMenuContent>
      <DropdownMenuItem @click="logout">Logout</DropdownMenuItem>
    </DropdownMenuContent>
  </DropdownMenu>
</template>

<script setup lang="ts">
const { $auth } = useNuxtApp()

const { data: userData } = await useFetch('/api/user-data')

const userInitials = getInitials(userData.value.name)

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

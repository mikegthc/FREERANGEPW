<template>
  <DropdownMenu>
    <DropdownMenuTrigger>
      <Avatar class="bg-blue-600 text-white">
        <AvatarFallback>AI</AvatarFallback>
      </Avatar>
    </DropdownMenuTrigger>
    <DropdownMenuContent>
      <DropdownMenuItem @click="logout">Logout</DropdownMenuItem>
    </DropdownMenuContent>
  </DropdownMenu>
</template>

<script setup lang="ts">
const { $auth } = useNuxtApp()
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

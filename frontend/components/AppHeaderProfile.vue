<template>
  <DropdownMenu>
    <DropdownMenuTrigger>
      <Avatar class="bg-blue-600 text-white">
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
const userCookie = useCookie<User>('app_user')

const userInitials = computed(() => {
  return userCookie.value && userCookie.value.name
    ? getInitials(userCookie.value.name)
    : 'AI'
})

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

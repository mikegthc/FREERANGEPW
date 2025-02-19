export default defineNuxtRouteMiddleware(async (to) => {
  // Skip middleware for login page
  if (to.path === '/login') {
    return
  }

  const authStore = useAuthStore()
  const { $auth } = useNuxtApp()
  
  // If not authenticated, try to refresh token
  if (!authStore.isAuthenticated) {
    const refreshed = await $auth.refreshToken()
    if (!refreshed) {
      return navigateTo('/login')
    }
  }
})

export default defineNuxtRouteMiddleware(async (to) => {
  // Skip middleware for login page and public routes
  if (to.path === '/login') {
    return
  }

  const { $auth } = useNuxtApp()
  const authToken = useCookie('auth_token')
  
  // If no token exists or token is expired, try to refresh
  if (!authToken.value) {
    const refreshed = await $auth.refreshToken()
    if (!refreshed) {
      // If refresh fails, redirect to login
      return navigateTo('/login')
    }
  }
})

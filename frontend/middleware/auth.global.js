export default defineNuxtRouteMiddleware(async (to) => {
  // Skip middleware for login page and public routes
  if (to.path === '/login') {
    return
  }

  const nuxtApp = useNuxtApp()
  const $auth = nuxtApp?.$auth
  const authToken = useCookie('auth_token')

  // If auth plugin is not registered, skip refresh attempt
  if (!$auth) {
    if (!authToken.value) {
      return navigateTo('/login')
    }
    return
  }

  // If no token exists or token is expired, try to refresh
  if (!authToken.value) {
    const refreshed = await $auth.refreshToken?.()
    if (!refreshed) {
      // If refresh fails, redirect to login
      const encodedRedirect = encodeURIComponent(to.fullPath)
      return navigateTo(`/login?redirect=${encodedRedirect}`)
    }
  }
})

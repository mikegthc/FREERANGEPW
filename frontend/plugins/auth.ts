import { useAuthStore } from '~/store/auth'

export default defineNuxtPlugin((nuxtApp) => {
  // Initialize auth store from cookie on app startup
  const authStore = useAuthStore()
  const authCookie = useCookie('auth_token')

  if (authCookie.value) {
    authStore.setAccessToken(authCookie.value)
  }

  return {
    provide: {
      auth: {
        login: async (email: string, password: string) => {
          try {
            const config = useRuntimeConfig()
            const response: any = await $fetch(`/api/login`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: { email, password }
            })

            const { access_token, expires_in, refresh_token, user } =
              await response
            // Save the token in a cookie
            const authCookie = useCookie('auth_token', {
              secure: true,
              expires: new Date(
                Date.now() + 1000 * Number.parseInt(expires_in)
              ),
              sameSite: 'strict',
              httpOnly: true
            })
            const refreshCookie = useCookie('refresh_token', {
              secure: true,
              expires: new Date(
                Date.now() + 1000 * Number.parseInt(expires_in)
              ),
              sameSite: 'strict',
              httpOnly: true
            })
            const userCookie = useCookie('auth_user', {
              secure: true,
              expires: new Date(
                Date.now() + 1000 * Number.parseInt(expires_in)
              ),
              sameSite: 'strict',
              httpOnly: true
            })
            authCookie.value = access_token
            refreshCookie.value = refresh_token
            userCookie.value = user

            // Update auth store
            authStore.setAccessToken(access_token)

            return response.data
          } catch (error) {
            console.error('Login error:', error)
            throw error
          }
        },

        refreshToken: async () => {
          try {
            const response = await $fetch<{
              access_token: string
              expires_in: string
              refresh_token: string
            }>(`/api/login/refresh-token`, {
              method: 'POST',
              headers: {
                'Content-Type': 'application/json'
              }
            })

            const { access_token, expires_in, refresh_token } = response

            // Save the token in a cookie
            const authCookie = useCookie('auth_token', {
              secure: true,
              expires: new Date(
                Date.now() + 1000 * Number.parseInt(expires_in)
              ),
              sameSite: 'strict',
              httpOnly: true
            })
            authCookie.value = access_token

            const refreshCookie = useCookie('refresh_token', {
              secure: true,
              expires: new Date(
                Date.now() + 1000 * Number.parseInt(expires_in)
              ),
              sameSite: 'strict',
              httpOnly: true
            })
            refreshCookie.value = refresh_token

            // Update auth store
            authStore.setAccessToken(access_token)

            return true
          } catch (error) {
            console.error('Token refresh error:', error)
            return false
          }
        },

        logout: async () => {
          try {
            const config = useRuntimeConfig()
            // Call backend logout to blacklist tokens
            await $fetch(`${config.backendUrl}/api/v1/logout`, {
              method: 'POST',
              credentials: 'include'
            })
            const authCookie = useCookie('auth_token')
            authCookie.value = null // Remove the cookie
            const refreshCookie = useCookie('refresh_token')
            refreshCookie.value = null // Remove the cookie
            const userCookie = useCookie('auth_user')
            userCookie.value = null // Remove the cookie

            // Clear auth store
            authStore.clearAuth()
          } catch (error) {
            console.error('Logout error:', error)
          } finally {
            // Clear local auth state regardless of API call success
            const authToken = useCookie('auth_token')
            authToken.value = null
            navigateTo('/login')
          }
        }
      }
    }
  }
})

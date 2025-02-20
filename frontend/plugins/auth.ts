export default defineNuxtPlugin((nuxtApp) => {
  return {
    provide: {
      auth: {
        login: async (email: string, password: string) => {
          try {
            const config = useRuntimeConfig()
            const response: any = await $fetch(
              `${config.public.backendUrl}/api/v1/login/`,
              {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: { email, password }
              }
            )

            const { access_token, expires_in } = response

            // Save the token in a cookie
            const authToken = useCookie('auth_token', {
              secure: true,
              expires: new Date(
                Date.now() + 1000 * Number.parseInt(expires_in)
              ),
              sameSite: 'strict'
            })
            authToken.value = access_token

            return response.data
          } catch (error) {
            console.error('Login error:', error)
            throw error
          }
        },

        refreshToken: async () => {
          try {
            const config = useRuntimeConfig()
            const response: { access_token: string } = await $fetch(
              `${config.public.API_URL}/login/refresh-token`,
              {
                method: 'POST',
                credentials: 'include' // important for cookies
              }
            )

            // Store new access token in memory
            const authStore = useAuthStore()
            authStore.setAccessToken(response.access_token)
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
            await $fetch(`${config.public.API_URL}/logout`, {
              method: 'POST',
              credentials: 'include'
            })
          } catch (error) {
            console.error('Logout error:', error)
          } finally {
            // Clear local auth state regardless of API call success
            const authStore = useAuthStore()
            authStore.clearAuth()
            navigateTo('/login')
          }
        }
      }
    }
  }
})

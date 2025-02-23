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
            const response = await $fetch<{ access_token: string }>(
              `${config.public.backendUrl}/api/v1/login/refresh-token`,
              {
                method: 'POST',
                credentials: 'include', // important for cookies
                headers: {
                  'Content-Type': 'application/json'
                }
              }
            )

            if (response.access_token) {
              // Save the new token in a cookie
              const authToken = useCookie('auth_token')
              authToken.value = response.access_token
              return true
            }
            return false
          } catch (error) {
            console.error('Token refresh error:', error)
            return false
          }
        },

        logout: async () => {
          try {
            const config = useRuntimeConfig()
            // Call backend logout to blacklist tokens
            await $fetch(`${config.public.backendUrl}/api/v1/logout`, {
              method: 'POST',
              credentials: 'include'
            })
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

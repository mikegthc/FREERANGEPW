export default defineNuxtPlugin((nuxtApp) => {
  return {
    provide: {
      auth: {
        login: async (email: string, password: string) => {
          try {
            const response: any = await $fetch('/api/login/', {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: { email, password }
            })

            const { access_token } = response

            // Save the token in a cookie
            const authToken = useCookie('auth_token', {
              secure: true,
              expires: new Date(Date.now() + 1000 * 60 * 60 * 24), // 24 hours
              sameSite: 'strict'
            })
            authToken.value = access_token

            return response.data
          } catch (error) {
            console.error('Login error:', error)
            throw error
          }
        },

        logout: () => {
          const authToken = useCookie('auth_token')
          authToken.value = null // Remove the cookie

          navigateTo('/login')
        }
      }
    }
  }
})

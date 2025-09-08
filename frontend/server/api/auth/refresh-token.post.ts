export default defineEventHandler(async (event) => {
  const runtimeConfig = useRuntimeConfig()
  console.log(runtimeConfig)
  const body = await readBody(event)

  const apiUrl = runtimeConfig.backendUrl + `/api/v1/login/refresh-token`
  try {
    const refresh_token = getCookie(event, 'refresh_token')
    if (refresh_token) {
      const response = await fetch(apiUrl, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Cookie: `refresh_token=${refresh_token}`
        }
      })
      const data = await response.json()
      if (data.access_token) {
        setCookie(event, 'auth_token', data.access_token, {
          httpOnly: true,
          path: '/',
          maxAge: 60 * 60 * 24,
          sameSite: 'strict',
          secure: true
        })
      }
      if (data.refresh_token) {
        setCookie(event, 'refresh_token', data.refresh_token, {
          httpOnly: true,
          path: '/',
          maxAge: 60 * 60 * 24,
          sameSite: 'strict',
          secure: true
        })
      }
      if (data.user) {
        setCookie(event, 'auth_user', JSON.stringify(data.user), {
          httpOnly: true,
          path: '/',
          maxAge: 60 * 60 * 24,
          sameSite: 'strict',
          secure: true
        })
      }

      return data
    } else {
      console.error('no refresh token')
    }
  } catch (error) {
    // TypeError: Failed to fetch
    console.error('There was an error', error)
  }
})

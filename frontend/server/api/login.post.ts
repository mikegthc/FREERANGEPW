export default defineEventHandler(async (event) => {
  const runtimeConfig = useRuntimeConfig()
  console.log(runtimeConfig)
  const body = await readBody(event)

  const apiUrl = runtimeConfig.backendUrl + `/api/v1/login`
  try {
    const response = await fetch(apiUrl, {
      method: 'POST',
      body: JSON.stringify(body),
      headers: {
        'Content-Type': 'application/json'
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
  } catch (error) {
    // TypeError: Failed to fetch
    console.error('There was an error', error)
  }
})

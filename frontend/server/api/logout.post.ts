export default defineEventHandler(async (event) => {
  const runtimeConfig = useRuntimeConfig()
  console.log(runtimeConfig)
  const body = await readBody(event)

  const apiUrl = runtimeConfig.backendUrl + `/api/v1/logout`
  try {
    const response = await fetch(apiUrl, {
      method: 'POST',
      body: JSON.stringify(body),
      headers: {
        'Content-Type': 'application/json'
      }
    })
    const data = await response.json()

    setCookie(event, 'auth_token', '', {
      httpOnly: true,
      path: '/',
      expires: new Date(0),
      sameSite: 'strict',
      secure: true
    })

    setCookie(event, 'refresh_token', '', {
      httpOnly: true,
      path: '/',
      expires: new Date(0),
      sameSite: 'strict',
      secure: true
    })

    setCookie(event, 'auth_user', '', {
      httpOnly: true,
      path: '/',
      expires: new Date(0),
      sameSite: 'strict',
      secure: true
    })

    return data
  } catch (error) {
    // TypeError: Failed to fetch
    console.error('There was an error', error)
  }
})

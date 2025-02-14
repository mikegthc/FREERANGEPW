export default defineEventHandler(async (event) => {
  const runtimeConfig = useRuntimeConfig()
  const body = await readBody(event)

  const apiUrl = runtimeConfig.API_URL + `/login`

  try {
    const formData = new FormData()
    formData.append('email', body.email)
    formData.append('password', body.password)
    const response = await fetch(apiUrl, {
      method: 'POST',
      body: formData
    })

    return response
  } catch (error) {
    // TypeError: Failed to fetch
    console.error('There was an error', error)
  }
})

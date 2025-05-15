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

    return response
  } catch (error) {
    // TypeError: Failed to fetch
    console.error('There was an error', error)
  }
})

export default defineEventHandler(async (event) => {
  const runtimeConfig = useRuntimeConfig()
  const body = await readBody(event)
  body.status = true

  const id = event.context.params?.id

  // let token = getCookie(event, 'token') || 0

  const apiUrl = runtimeConfig.backendUrl + `/documents/${id}/keyword_placements`

  try {
    const response = await fetch(apiUrl, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
        // Authorization: `Bearer ${token}`
      },
      body: JSON.stringify(body)
    })

    return response
  } catch (error) {
    // TypeError: Failed to fetch
    console.error('There was an error', error)
  }
})

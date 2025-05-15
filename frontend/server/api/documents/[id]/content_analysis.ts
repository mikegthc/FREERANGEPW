export default defineEventHandler(async (event) => {
  const runtimeConfig = useRuntimeConfig()

  const id = event.context.params?.id
  // let token = getCookie(event, 'token') || 0

  const apiUrl = runtimeConfig.backendUrl + `/documents/${id}/content_analysis`

  try {
    const response = await fetch(apiUrl, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json'
        // Authorization: `Bearer ${token}`
      }
    })

    if (response.ok) {
      return response
    }
  } catch (error) {
    // TypeError: Failed to fetch
    console.error('There was an error', error)
  }
})

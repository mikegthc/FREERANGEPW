export default defineEventHandler(async (event) => {
  const runtimeConfig = useRuntimeConfig()

  const id = event.context.params?.id
  // let token = getCookie(event, 'token') || 0

  const apiUrl = runtimeConfig.backendUrl + `/documents/${id}/competitor_analysis`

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
    } else {
      return new Response(
        JSON.stringify({
          detail:
            'We’re having trouble retrieving competitor analysis data right now. Please try again later.'
        }),
        {
          status: 500,
          headers: { 'Content-Type': 'application/json' }
        }
      )
    }
  } catch (error) {
    // TypeError: Failed to fetch
    console.error('There was an error', error)
  }
})

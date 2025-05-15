export default defineEventHandler(async (event) => {
  const runtimeConfig = useRuntimeConfig()

  const id = event.context.params?.id
  // let token = getCookie(event, 'token') || 0

  const apiUrl = runtimeConfig.backendUrl + `/documents/${id}/seo_structure`

  try {
    const response = await fetch(apiUrl, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json'
        // Authorization: `Bearer ${token}`
      }
    })
    console.log('[DEBUG] SEO Structure API response:', response.status)

    if (response.ok) {
      const data = await response.json()
      return data
    } else {
      return new Response(
        JSON.stringify({
          detail:
            "We're having trouble retrieving seo structure data right now. Please try again later."
        }),
        {
          status: 500,
          headers: { 'Content-Type': 'application/json' }
        }
      )
    }
  } catch (error) {
    // TypeError: Failed to fetch
    console.error('There was an error fetching SEO Structure data:', error)
    return {
      detail: 'Failed to fetch SEO Structure data'
    }
  }
})

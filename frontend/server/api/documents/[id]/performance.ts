export default defineEventHandler(async (event) => {
  const runtimeConfig = useRuntimeConfig()

  const id = event.context.params?.id
  // let token = getCookie(event, 'token') || 0

  const apiUrl = runtimeConfig.backendUrl + `/documents/${id}/performance`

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
      if (response.status === 503) {
        return response
      } else {
        return new Response(
          JSON.stringify({
            detail:
              'We’re having trouble retrieving performance data right now. Please try again later.'
          }),
          {
            status: 500,
            headers: { 'Content-Type': 'application/json' }
          }
        )
      }
    }
  } catch (error) {
    console.error('Error:', error)
  }
})

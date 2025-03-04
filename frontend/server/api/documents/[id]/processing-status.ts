export default defineEventHandler(async (event) => {
  const runtimeConfig = useRuntimeConfig()
  const id = event.context.params?.id
  const token = getCookie(event, 'auth_token') || 0

  const apiUrl = runtimeConfig.public.backendUrl + `/api/v1/seo/briefs/${id}/processing-status`

  try {
    const response = await fetch(apiUrl, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`
      }
    })

    if (response.ok) {
      const data = await response.json()
      return data
    } else {
      return new Response(
        JSON.stringify({
          detail: 'Error fetching processing status'
        }),
        {
          status: response.status,
          headers: { 'Content-Type': 'application/json' }
        }
      )
    }
  } catch (error) {
    console.error('Error fetching processing status:', error)
    return new Response(
      JSON.stringify({
        detail: 'Internal server error'
      }),
      {
        status: 500,
        headers: { 'Content-Type': 'application/json' }
      }
    )
  }
}) 
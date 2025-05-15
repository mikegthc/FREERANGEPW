export default defineEventHandler(async (event) => {
  const runtimeConfig = useRuntimeConfig()

  const id = event.context.params?.id

  // let token = getCookie(event, 'token') || 0

  const apiUrl = runtimeConfig.backendUrl + `/documents/keyword_placements/${id}`

  try {
    const response = await fetch(apiUrl, {
      method: 'DELETE',
      headers: {
        'Content-Type': 'application/json'
        // Authorization: `Bearer ${token}`
      }
    })

    return response
  } catch (error) {
    // TypeError: Failed to fetch
    console.error('There was an error', error)
  }
})

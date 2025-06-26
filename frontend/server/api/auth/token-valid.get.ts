export default defineEventHandler(async (event) => {
  const runtimeConfig = useRuntimeConfig()

  const authToken = getCookie(event, 'auth_token')
  if (authToken && authToken.length > 0) {
    return
  } else {
    setResponseStatus(event, 401)

    return { error: 'Unauthorized' }
  }
})

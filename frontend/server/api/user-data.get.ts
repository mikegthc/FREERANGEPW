export default defineEventHandler(async (event) => {
  const runtimeConfig = useRuntimeConfig()

  const authUserRaw = getCookie(event, 'auth_user')
  const authUser = authUserRaw ? JSON.parse(authUserRaw) : null
  return authUser
})

export default defineEventHandler(async (event) => {
  const config = useRuntimeConfig()
  const id = event.context.params?.id
  const body = await readBody(event)

  const data = await $fetch(
    `${config.API_URL}/documents/${id}/section_display`,
    {
      method: 'PUT',
      body
    }
  )

  return data
})

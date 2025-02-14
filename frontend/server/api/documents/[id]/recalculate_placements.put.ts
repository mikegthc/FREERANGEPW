export default defineEventHandler(async (event) => {
  const config = useRuntimeConfig()
  const id = event.context.params?.id

  const data = await $fetch(
    `${config.API_URL}/documents/${id}/recalculate_placements`,
    {
      method: 'GET'
    }
  )

  return data
})

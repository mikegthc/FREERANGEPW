import { defineEventHandler, createError, readBody } from 'h3'
import { useRuntimeConfig } from '#imports'

export default defineEventHandler(async (event) => {
  const config = useRuntimeConfig()
  const id = event.context.params?.id
  
  // Read body to get force parameter, defaults to true
  const body = await readBody(event).catch(() => ({}))
  const force = body.force !== undefined ? body.force : true

  try {
    const data = await $fetch(
      `${config.public.backendUrl}/api/v1/seo/briefs/${id}/recalculate_placements`,
      {
        method: 'POST',
        body: { force }
      }
    )

    return data
  } catch (error) {
    console.error('Error recalculating placements:', error)
    throw createError({
      statusCode: 500,
      message: 'Failed to recalculate keyword placements'
    })
  }
})

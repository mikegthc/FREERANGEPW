import { defineEventHandler, createError, proxyRequest } from 'h3'
import { useRuntimeConfig } from '#imports'

export default defineEventHandler(async (event) => {
  const config = useRuntimeConfig()

  // Only handle /api/* routes
  if (!event.path?.startsWith('/api/')) return

  // Map frontend routes to backend routes
  const routeMap = {
    // Documents = Briefs mapping
    '/api/documents': '/api/v1/seo/briefs',
    '/api/documents/(\\d+)': '/api/v1/seo/briefs/$1',
    '/api/documents/(\\d+)/overview': '/api/v1/seo/briefs/$1/overview',
    '/api/documents/(\\d+)/performance': '/api/v1/seo/briefs/$1/performance',
    '/api/documents/(\\d+)/keyword_analysis':
      '/api/v1/seo/briefs/$1/keyword_analysis',
    '/api/documents/(\\d+)/competitor_analysis':
      '/api/v1/seo/briefs/$1/competitor_analysis',
    '/api/documents/(\\d+)/seo_structure':
      '/api/v1/seo/briefs/$1/seo_structure',
    '/api/documents/(\\d+)/content_analysis':
      '/api/v1/seo/briefs/$1/content_analysis',
    '/api/documents/(\\d+)/section_text': '/api/v1/seo/briefs/$1/section_text',
    '/api/documents/(\\d+)/section_display':
      '/api/v1/seo/briefs/$1/section_display',
    '/api/documents/(\\d+)/keyword_placements':
      '/api/v1/seo/briefs/$1/keyword_placements',
    '/api/documents/keyword_placements/(\\d+)': '/api/v1/seo/brief-keywords/$1',

    // Auth routes
    '/api/loggin': '/api/v1/login/',
    '/api/login/refresh-token': '/api/v1/login/refresh-token',
    '/api/logout': '/api/v1/logout',

    // Keywords
    '/api/keywords/(\\d+)': '/api/v1/seo/keywords/$1'
  }

  // Find matching route
  const matchingRoute = Object.entries(routeMap).find(([pattern]) => {
    return new RegExp(`^${pattern}$`).test(event.path)
  })

  if (matchingRoute) {
    const [pattern, target] = matchingRoute
    const newPath = event.path.replace(new RegExp(`^${pattern}$`), target)

    try {
      // Get the backend URL from config
      const backendUrl = config.public.backendUrl as string
      if (!backendUrl) {
        throw createError({
          statusCode: 500,
          message: 'Backend URL not configured'
        })
      }

      // Create headers object with proper typing
      const headers = new Headers(event.node.req.headers as HeadersInit)
      headers.set('host', new URL(backendUrl).host)

      // Proxy the request to the backend
      const response = await proxyRequest(event, backendUrl + newPath, {
        headers
      })

      return response
    } catch (err) {
      // Type guard for Error objects
      if (err instanceof Error) {
        console.error('API Proxy Error:', err.message)
        throw createError({
          statusCode: (err as any).statusCode || 500,
          message: err.message || 'Internal Server Error'
        })
      }
      // Generic error handling
      console.error('API Proxy Error:', err)
      throw createError({
        statusCode: 500,
        message: 'Internal Server Error'
      })
    }
  }
})

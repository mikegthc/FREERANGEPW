import {
  defineEventHandler,
  createError,
  proxyRequest,
  getRequestHeaders,
  getCookie
} from 'h3'
import { useRuntimeConfig } from '#imports'

export default defineEventHandler(async (event) => {
  const config = useRuntimeConfig()

  // Only handle /api/* routes
  if (!event.path?.startsWith('/api/')) return

  // Debug logging
  const incomingHeaders = getRequestHeaders(event)
  console.log('[DEBUG] API Middleware - Incoming Headers:', incomingHeaders)
  console.log(
    '[DEBUG] API Middleware - Incoming Auth:',
    incomingHeaders.authorization || 'No Auth Header'
  )

  // Map frontend routes to backend routes
  const routeMap = {
    // Documents = Briefs mapping
    '/api/documents': '/api/v1/seo/briefs',
    '/api/documents/(\\d+)': '/api/v1/seo/briefs/$1',
    '/api/documents/(\\d+)/overview': '/api/v1/seo/briefs/$1/overview',
    '/api/documents/(\\d+)/performance': '/api/v1/seo/briefs/$1/performance',
    '/api/documents/(\\d+)/keyword_analysis':
      '/api/v1/seo/briefs/$1/keyword_analysis',
    '/api/documents/(\\d+)/metadata': '/api/v1/seo/briefs/$1/metadata',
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
    '/api/documents/keyword_placements/(\\d+)':
      '/api/v1/seo/briefs/keyword_placements/$1',
    '/api/documents/(\\d+)/process': '/api/v1/seo/briefs/$1/process',
    '/api/documents/(\\d+)/reprocess':
      '/api/v1/seo/briefs/$1/process?force=true',
    '/api/documents/(\\d+)/processing-status':
      '/api/v1/seo/briefs/$1/processing-status',
    '/api/documents/(\\d+)/recalculate_placements':
      '/api/v1/seo/briefs/$1/recalculate_placements',

    // Auth routes
    '/api/login': '/api/v1/login/',
    '/api/login/refresh-token': '/api/v1/login/refresh-token',
    '/api/logout': '/api/v1/logout',

    // Keywords
    '/api/keywords/(\\d+)': '/api/v1/seo/keywords/$1',
    '/api/documents/(\\d+)/addKeyword': '/api/v1/seo/briefs/$1/addKeywords',

    // Monitoring Dashboard routes
    '/api/monitoring/tasks/active': '/api/v1/monitoring/tasks/active',
    '/api/monitoring/tasks/stuck': '/api/v1/monitoring/tasks/stuck',
    '/api/monitoring/tasks/(\\d+)/reset': '/api/v1/monitoring/tasks/$1/reset'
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

      // Get auth token from cookie
      const authToken = getCookie(event, 'auth_token')

      // Check for auth token on protected routes
      if (!authToken && event.path !== '/api/login') {
        throw createError({
          statusCode: 401,
          message: 'Not authenticated'
        })
      }

      // Get original request headers and convert to record
      const originalHeaders = Object.fromEntries(
        Object.entries(getRequestHeaders(event)).filter(
          ([_, value]) => value !== undefined
        )
      )

      // Create headers object with required fields
      const headers = {
        ...originalHeaders,
        host: new URL(backendUrl).host,
        ...(authToken && { Authorization: `Bearer ${authToken}` })
      }
      console.log(event)
      // Proxy the request to the backend
      return await proxyRequest(event, backendUrl + newPath, { headers })
    } catch (err) {
      // Type guard for Error objects
      if (err instanceof Error) {
        console.error('[DEBUG] API Proxy Error:', err.message)
        throw createError({
          statusCode: (err as any).statusCode || 500,
          message: err.message || 'Internal Server Error'
        })
      }
      // Generic error handling
      console.error('[DEBUG] API Proxy Error:', err)
      throw createError({
        statusCode: 500,
        message: 'Internal Server Error'
      })
    }
  }
})

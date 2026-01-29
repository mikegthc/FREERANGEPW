import {
  defineEventHandler,
  createError,
  proxyRequest,
  getRequestHeaders,
  getCookie,
  parseCookies,
  getQuery
} from 'h3'
import { useRuntimeConfig } from '#imports'

export default defineEventHandler(async (event) => {
  const config = useRuntimeConfig()

  // Only handle /api/* routes
  if (!event.path?.startsWith('/api/')) return

  // Debug logging
  const incomingHeaders = getRequestHeaders(event)
  // Map frontend routes to backend routes
  const routeMap = {
    // Master Document routes

    '/api/master-documents': '/api/v1/seo/documents',
    '/api/master-documents/(\\d+)': '/api/v1/seo/documents/$1',

    // Documents = Briefs mapping
    '/api/documents': '/api/v1/seo/briefs',
    '/api/documents/(\\d+)': '/api/v1/seo/briefs/$1',
    '/api/documents/(\\d+)/overview': '/api/v1/seo/briefs/$1/overview',
    '/api/documents/(\\d+)/performance': '/api/v1/seo/briefs/$1/performance',
    '/api/documents/(\\d+)/keyword_analysis':
      '/api/v1/seo/briefs/$1/keyword_analysis',
    '/api/documents/(\\d+)/keyword_analysis/preview':
      '/api/v1/seo/briefs/$1/keyword_analysis/preview',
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

    // OAuth routes
    '/api/auth/allianz': '/api/v1/auth/allianz',
    '/api/auth/callback': '/api/v1/auth/callback',

    // Tenant User routes
    '/api/seo/tenant-users': '/api/v1/seo/tenant-users',

    // Keywords
    '/api/keywords/(\\d+)': '/api/v1/seo/keywords/$1',
    '/api/documents/(\\d+)/add_keywords': '/api/v1/seo/briefs/$1/add_keywords',
    '/api/documents/(\\d+)/get_keywords_by_ids':
      '/api/v1/seo/briefs/$1/get_keywords_by_ids',
    '/api/documents/(\\d+)/bulkEdit': '/api/v1/seo/keywords/$1/batch',

    // Content Optimization Endpoints
    '/api/content-optimizations': '/api/v1/seo/content-optimizations',
    '/api/content-optimizations/(\\d+)': '/api/v1/seo/content-optimizations/$1',
    '/api/content-optimizations/(\\d+)/page_contents':
      '/api/v1/seo/content-optimizations/$1/page_contents',
    '/api/content-optimizations/(\\d+)/page_contents/delete-multi':
      '/api/v1/seo/content-optimizations/$1/page_contents/delete-multi',
    '/api/content-optimizations/(\\d+)/page_contents/restore-multi':
      '/api/v1/seo/content-optimizations/$1/page_contents/restore-multi',
    '/api/content-optimizations/(\\d+)/page_contents/create-multi':
      '/api/v1/seo/content-optimizations/$1/page_contents/create-multi',
    '/api/content-optimizations/(\\d+)/page_contents/(\\d+)':
      '/api/v1/seo/content-optimizations/$1/page_contents/$2',
    '/api/content-optimizations/(\\d+)/page_contents/(\\d+)/rewrite':
      '/api/v1/seo/content-optimizations/$1/page_contents/$2/rewrite',
    '/api/content-optimizations/(\\d+)/page_contents/rewrite-multi':
      '/api/v1/seo/content-optimizations/$1/page_contents/rewrite-multi',
    '/api/content-optimizations/(\\d+)/page_contents/replace-multi':
      '/api/v1/seo/content-optimizations/$1/page_contents/replace-multi',
    '/api/content-optimizations/(\\d+)/page_contents/(\\d+)/generate':
      '/api/v1/seo/content-optimizations/$1/page_contents/$2/generate',
    '/api/content-optimizations/(\\d+)/metadata':
      '/api/v1/seo/content-optimizations/$1/metadata',
    '/api/content-optimizations/(\\d+)/metadata/restore':
      '/api/v1/seo/content-optimizations/$1/metadata/restore',
    '/api/content-optimizations/(\\d+)/metadata/rewrite':
      '/api/v1/seo/content-optimizations/$1/metadata/rewrite',
    '/api/content-optimizations/(\\d+)/ai_headlines':
      '/api/v1/seo/content-optimizations/$1/ai_headlines',
    '/api/content-optimizations/(\\d+)/generate_headlines':
      '/api/v1/seo/content-optimizations/$1/generate_headlines',
    '/api/content-optimizations/(\\d+)/share':
      '/api/v1/seo/content-optimizations/$1/share',
    '/api/content-optimizations/(\\d+)/shared_to':
      '/api/v1/seo/content-optimizations/$1/shared_to',
    '/api/content-optimizations/(\\d+)/process':
      '/api/v1/seo/content-optimizations/$1/process',
    '/api/content-optimizations/(\\d+)/processing-status':
      '/api/v1/seo/content-optimizations/$1/processing-status',

    // Projects
    '/api/projects': '/api/v1/seo/projects',
    '/api/projects/(\\d+)': '/api/v1/seo/projects/$1',

    // Monitoring Dashboard routes
    '/api/monitoring/tasks/active': '/api/v1/monitoring/tasks/active',
    '/api/monitoring/tasks/stuck': '/api/v1/monitoring/tasks/stuck',
    '/api/monitoring/tasks/(\\d+)/reset': '/api/v1/monitoring/tasks/$1/reset',

    // Tasks
    '/api/tasks/info/([^/]+)': '/api/v1/tasks/info/$1',

    // Version endpoint
    '/api/version': '/api/v1/version'
  }

  // Find matching route
  const matchingRoute = Object.entries(routeMap).find(([pattern]) => {
    // Extract just the path part without query parameters
    const pathWithoutQuery = event.path.split('?')[0]
    return new RegExp(`^${pattern}$`).test(pathWithoutQuery)
  })

  if (matchingRoute) {
    const [pattern, target] = matchingRoute

    // Extract path without query parameters
    const pathWithoutQuery = event.path.split('?')[0]

    // Replace just the path part
    const newPathWithoutQuery = pathWithoutQuery.replace(
      new RegExp(`^${pattern}$`),
      target
    )

    // Get query string if it exists
    const queryString = event.path.includes('?')
      ? event.path.substring(event.path.indexOf('?'))
      : ''

    // Combine new path with original query string
    const newPath = newPathWithoutQuery + queryString

    console.log(`[DEBUG] API Middleware - Mapping ${event.path} to ${newPath}`)

    try {
      // Get the backend URL from config
      const backendUrl = config.backendUrl as string
      if (!backendUrl) {
        throw createError({
          statusCode: 500,
          message: 'Backend URL not configured'
        })
      }

      // Get auth token from cookie
      const authToken = getCookie(event, 'auth_token')
      console.log('[DEBUG] API Middleware - auth_token:', authToken)

      // Check for auth token on protected routes
      // Skip auth check for OAuth routes
      const publicRoutes = [
        '/api/login',
        '/api/auth/allianz',
        '/api/auth/callback',
        '/api/version'
      ]
      if (!authToken && !publicRoutes.includes(pathWithoutQuery)) {
        console.log('[DEBUG] API Middleware - Not authenticated')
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

      // For OAuth routes, we need to handle redirects specially
      if (
        pathWithoutQuery === '/api/auth/allianz' ||
        pathWithoutQuery === '/api/auth/callback'
      ) {
        console.log(`OAuth route detected: ${event.path}`)

        // Get all cookies from the request
        const cookies = parseCookies(event)

        // Add cookies to headers if they exist
        if (cookies) {
          const cookieHeader = Object.entries(cookies)
            .map(([key, value]) => `${key}=${value}`)
            .join('; ')

          if (cookieHeader) {
            headers.cookie = cookieHeader
          }
        }

        try {
          // For callback, ensure all query parameters are forwarded
          let targetUrl = backendUrl + newPath
          if (pathWithoutQuery === '/api/auth/callback') {
            const url = new URL(targetUrl)
            const query = getQuery(event)

            // Add all query parameters to the URL
            Object.entries(query).forEach(([key, value]) => {
              if (typeof value === 'string') {
                url.searchParams.append(key, value)
              } else if (Array.isArray(value)) {
                value.forEach((v) => url.searchParams.append(key, v))
              }
            })

            targetUrl = url.toString()
          }

          // Proxy the request to the backend
          console.log(`Proxying request to: ${targetUrl}`)
          const response = await proxyRequest(event, targetUrl, {
            headers,
            // Don't follow redirects automatically
            fetchOptions: {
              redirect: 'manual',
              credentials: 'include' // Important for cookies
            }
          })
          return response
        } catch (oauthErr) {
          console.error(`OAuth Error:`, oauthErr)
          throw oauthErr
        }
      }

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

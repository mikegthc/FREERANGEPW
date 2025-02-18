import { $fetch } from 'ofetch'
import chalk from 'chalk'
import type { Document, DocumentOverview, DocumentPerformance, KeywordPlacement } from '../composables/useApi'

// Test configuration
const config = {
  backendUrl: process.env.BACKEND_URL || 'http://localhost:8000',
  adminEmail: process.env.ADMIN_EMAIL || 'admin@example.com',
  adminPassword: process.env.ADMIN_PASSWORD || 'admin123'
}

// Test data
const TEST_TENANT = {
  name: "Frontend Test AG",
  description: "Test company for frontend integration",
  domain: "frontendtest.com"
}

const TEST_DOCUMENT = {
  title: 'Test Document',
  description: 'Test document for frontend integration',
  status: 'draft',
  priority: 1,
  focus_keyword: 'test keyword',
  country: 'de',
  language: 'de',
  url: 'https://www.allianz.de/auto/kfz-versicherung/',
  brief_metadata: {
    test_key: 'test_value'
  }
}

const TEST_TRACKED_PAGE = {
  main_url: 'https://www.allianz.de/auto/kfz-versicherung/',
  language: 'DE',
  status: 'ACTIVE',
  page_type: 'LANDING',
  kpi_data: {}
}

const TEST_HEADING = {
  text: "Test Heading",
  position: 1,
  level: 1
}

const TEST_SNAPSHOT = {
  tracked_page_id: null,
  url: 'https://www.allianz.de/auto/kfz-versicherung/',
  content_hash: 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
  raw_html: '<html><body><h1>Test Document</h1></body></html>',
  page_metadata: {},
  scraped_at: new Date().toISOString()
}

interface User {
  id: number
  email: string
  is_active: boolean
  is_superuser: boolean
}

// Helper functions
const log = {
  info: (msg: string) => console.log(chalk.blue('ℹ'), msg),
  success: (msg: string) => console.log(chalk.green('✓'), msg),
  error: (msg: string) => console.log(chalk.red('✗'), msg),
  warn: (msg: string) => console.log(chalk.yellow('⚠'), msg),
  debug: (msg: string) => console.log(chalk.gray('🔍'), msg)
}

async function testEndpoint<T>(
  method: string,
  endpoint: string,
  options: any = {},
  expectedStatus = 200
): Promise<T> {
  const url = `${config.backendUrl}/api/v1${endpoint}`
  log.debug(`Making ${method} request to ${url}`)
  
  try {
    const response = await $fetch<T>(url, {
      ...options,
      method,
      retry: 0
    })
    log.success(`${method} ${endpoint} - Success`)
    return response
  } catch (error: any) {
    log.error(`${method} ${endpoint} - Failed: ${error.message}`)
    log.debug('Error details:')
    log.debug(JSON.stringify(error.response?._data || error, null, 2))
    
    if (error.response?.status !== expectedStatus) {
      throw error
    }
    return error.response?._data
  }
}

async function runTests() {
  log.info('Starting integration tests...')
  log.info(`Using backend URL: ${config.backendUrl}`)
  let accessToken: string
  let currentUser: User
  let tenantId: string
  let documentId: string
  let keywordPlacementId: string

  try {
    // Test 1: Login
    log.info('Testing login...')
    const loginResponse = await testEndpoint<{ access_token: string }>('POST', '/login/', {
      body: {
        email: config.adminEmail,
        password: config.adminPassword
      }
    })
    accessToken = loginResponse.access_token
    log.success('Login successful')

    // Common request options with auth
    const authOptions = {
      headers: {
        Authorization: `Bearer ${accessToken}`
      }
    }

    // Get current user
    log.info('Getting current user...')
    currentUser = await testEndpoint<User>('GET', '/users/me', authOptions)
    log.success('Got current user')

    // Test 2: Create Tenant
    log.info('Testing tenant creation...')
    const tenantResponse = await testEndpoint<{ id: string }>('POST', '/seo/tenants', {
      ...authOptions,
      body: TEST_TENANT
    })
    tenantId = tenantResponse.id
    log.success(`Tenant created with ID: ${tenantId}`)

    // Test 3: Create Document
    log.info('Testing document creation...')
    const createResponse = await testEndpoint<{ id: string }>('POST', '/seo/briefs', {
      ...authOptions,
      body: {
        ...TEST_DOCUMENT,
        tenant_id: tenantId,
        created_by_id: currentUser.id
      }
    })
    documentId = createResponse.id
    log.success(`Document created with ID: ${documentId}`)

    // Test 4: Get Document
    log.info('Testing document retrieval...')
    const document = await testEndpoint<Document>('GET', `/seo/briefs/${documentId}`, authOptions)
    log.success('Document retrieved successfully')

    // Test 5: Get Document Overview
    log.info('Testing document overview...')
    const overview = await testEndpoint<DocumentOverview>(
      'GET',
      `/seo/briefs/${documentId}/overview`,
      authOptions
    )
    log.success('Document overview retrieved successfully')

    // Test 6: Get Document Performance
    log.info('Testing document performance...')
    const performance = await testEndpoint<DocumentPerformance>(
      'GET',
      `/seo/briefs/${documentId}/performance`,
      authOptions
    )
    log.success('Document performance retrieved successfully')

    // Test 7: Update Section Text
    log.info('Testing section text update...')
    await testEndpoint(
      'PUT',
      `/seo/briefs/${documentId}/section_text`,
      {
        ...authOptions,
        body: {
          section: 'overview',
          text: 'Updated overview text'
        }
      }
    )
    log.success('Section text updated successfully')

    // Test 8: Update Section Display
    log.info('Testing section display update...')
    await testEndpoint(
      'PUT',
      `/seo/briefs/${documentId}/section_display`,
      {
        ...authOptions,
        body: {
          section: 'overview',
          status: false
        }
      }
    )
    log.success('Section display updated successfully')

    // Test 9: Create Keyword Placement
    log.info('Testing keyword placement creation...')
    
    // First create a tracked page
    log.info('Creating tracked page...')
    const trackedPageResponse = await testEndpoint<{ id: number }>(
      'POST',
      `/seo/tracked-pages`,
      {
        ...authOptions,
        body: {
          ...TEST_TRACKED_PAGE,
          brief_id: documentId,
          tenant_id: tenantId
        }
      }
    )
    const trackedPageId = trackedPageResponse.id
    log.success(`Tracked page created with ID: ${trackedPageId}`)

    // Then create a page snapshot
    log.info('Creating page snapshot...')
    const snapshotResponse = await testEndpoint<{ id: number }>(
      'POST',
      `/seo/tracked-pages/${trackedPageId}/snapshots`,
      {
        ...authOptions,
        body: TEST_SNAPSHOT
      }
    )
    const snapshotId = snapshotResponse.id
    log.success(`Page snapshot created with ID: ${snapshotId}`)

    // Then create a heading
    log.info('Creating heading...')
    const headingResponse = await testEndpoint<{ id: number }>(
      'POST',
      `/seo/snapshots/${snapshotId}/headings`,
      {
        ...authOptions,
        body: TEST_HEADING
      }
    )
    const headingId = headingResponse.id
    log.success(`Heading created with ID: ${headingId}`)

    // Now create the keyword placement
    const placementResponse = await testEndpoint<{ placement_id: string }>(
      'POST',
      `/seo/briefs/${documentId}/keyword_placements`,
      {
        ...authOptions,
        body: {
          heading_id: headingId,
          keyword_data_id: 1, // This should be a valid keyword ID from your database
          manual: true
        }
      }
    )
    keywordPlacementId = placementResponse.placement_id
    log.success(`Keyword placement created with ID: ${keywordPlacementId}`)

    // Test 10: Delete Keyword Placement
    log.info('Testing keyword placement deletion...')
    await testEndpoint(
      'DELETE',
      `/seo/briefs/keyword_placements/${keywordPlacementId}`,
      authOptions,
      204
    )
    log.success('Keyword placement deleted successfully')

    // Test 11: Delete Document
    log.info('Testing document deletion...')
    await testEndpoint(
      'DELETE',
      `/seo/briefs/${documentId}`,
      authOptions,
      204
    )
    log.success('Document deleted successfully')

    // Additional cleanup: Delete tenant
    log.info('Cleaning up: Deleting tenant...')
    await testEndpoint(
      'DELETE',
      `/seo/tenants/${tenantId}`,
      authOptions,
      204
    )
    log.success('Tenant deleted successfully')

    // Test 12: Logout
    log.info('Testing logout...')
    await testEndpoint('POST', '/logout', authOptions)
    log.success('Logout successful')

    log.success('\nAll tests completed successfully! 🎉')
  } catch (error: any) {
    log.error('\nTest suite failed!')
    log.error(`Error: ${error.message}`)
    if (error.response) {
      log.error('Response data:')
      console.error(error.response._data)
    }
    process.exit(1)
  }
}

// Run the tests
runTests().catch((error) => {
  log.error('Fatal error:')
  console.error(error)
  process.exit(1)
}) 
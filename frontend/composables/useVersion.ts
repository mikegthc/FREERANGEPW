import { ref } from 'vue'
import packageJson from '../package.json'

export interface Version {
  version: string
  build: string
}

export function useVersion(type: 'frontend' | 'backend') {
  const version = ref<Version>({ version: '...', build: '...' })

  if (type === 'frontend') {
    const frontendVersion = packageJson
    version.value = {
      version: frontendVersion.version || 'unknown',
      build: frontendVersion.build || 'unknown'
    }
  } else {
    // Fetch backend version
    const fetchBackendVersion = async () => {
      try {
        const config = useRuntimeConfig()
        const response = await fetch(`${config.public.backendUrl}/api/v1/version/`)
        if (response.ok) {
          const data = await response.json()
          version.value = data
        } else {
          version.value = { version: 'unknown', build: 'unknown' }
        }
      } catch (error) {
        console.error('Failed to fetch backend version:', error)
        version.value = { version: 'unknown', build: 'unknown' }
      }
    }

    // Call it immediately
    fetchBackendVersion()
  }

  return version
}
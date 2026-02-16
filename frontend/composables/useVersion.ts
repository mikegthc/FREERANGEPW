import { ref } from 'vue'

export interface Version {
  backendVersion: string
  frontendVersion: string
  build: string
}

export function useVersion() {
  const version = ref<Version>({ backendVersion: '...', frontendVersion: '...', build: '...' })

  // Fetch backend version
  const fetchBackendVersion = async () => {
    try {
      const response = await fetch('/api/version')
      if (response.ok) {
        const data = await response.json()
        version.value.backendVersion = data.version
        version.value.build = data.build
      } else {
        version.value.backendVersion = 'unknown'
        version.value.build = 'unknown'
      }
    } catch (error) {
      console.error('Failed to fetch backend version:', error)
      version.value.backendVersion = 'unknown'
      version.value.build = 'unknown'
    }
  }

  const fetchFrontendVersion = async () => {
    try {
      const response = await fetch('/version.txt')
      if (response.ok) {
        const data = await response.text()
        version.value.frontendVersion = data
      }
    } catch (error) {
      console.error('Failed to fetch frontend version:', error)
      version.value.frontendVersion = 'unknown'
    }
  }

  // Call it immediately
  fetchBackendVersion()
  fetchFrontendVersion()

  return version
}
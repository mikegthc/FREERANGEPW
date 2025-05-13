import { ref } from 'vue'

export interface Version {
  version: string
  build: string
}

export function useVersion() {
  const version = ref<Version>({ version: '...', build: '...' })

  // Fetch backend version
  const fetchBackendVersion = async () => {
    try {
      const response = await fetch('/api/version')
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
  return version
}
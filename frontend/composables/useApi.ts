import type { NitroFetchOptions } from 'nitropack'

// Types based on backend_api_todo.md
export interface Document {
  id: string
  name?: string
  url: string
  keyword: string
  page_type: string
  country: string
  language: string
  creation_date?: string
}

export interface DocumentOverview {
  section_text: string
  display: boolean
  ranking?: number
  heading?: string
}

export interface DocumentPerformance {
  section_text: string
  display: boolean
  metrics: {
    month: string
    clicks: number
    impressions: number
    ctr: string
    avg_positions: string
  }[]
  insights: string
}

export interface KeywordPlacement {
  heading_id: number
  keyword_data_id: number
  manual: boolean
  placement_id?: number
  status?: boolean
}

export interface ProcessingStatus {
  brief_id?: number
  status: string
  message?: string
  progress: number
  current_task: string | null
  started_at: string | null
  completed_at: string | null
  tasks: Record<
    string,
    {
      completed: boolean
      has_errors?: boolean
      started_at?: string
      completed_at?: string
      status?: string
    }
  >
  errors: Array<{ task: string; error: string; timestamp: string }>
  warnings?: Array<{ task: string; message: string; timestamp: string }>
  is_job_active?: boolean
}

export const useApi = () => {
  const config = useRuntimeConfig()

  // Default fetch options
  const defaultOptions: NitroFetchOptions<any> = {
    // Preserve Authorization header
    headers: useRequestHeaders(['cookie', 'authorization'])
  }

  const api = {
    // Documents (Briefs)
    async getDocuments() {
      return await $fetch<Document[]>('/api/documents', defaultOptions)
    },

    async getDocument(id: string) {
      return await $fetch<Document>(`/api/documents/${id}`, defaultOptions)
    },

    async createDocument(data: Partial<Document>) {
      return await $fetch<{ id: string }>('/api/documents', {
        ...defaultOptions,
        method: 'POST' as const,
        body: data
      })
    },

    async deleteDocument(id: string) {
      return await $fetch<{ message: string }>(`/api/documents/${id}`, {
        ...defaultOptions,
        method: 'DELETE' as const
      })
    },

    async processDocument(id: string) {
      return await $fetch<{ message: string }>(`/api/documents/${id}/process`, {
        ...defaultOptions,
        method: 'POST' as const
      })
    },

    async reprocessDocument(id: string) {
      return await $fetch<{ message: string }>(
        `/api/documents/${id}/reprocess`,
        {
          ...defaultOptions,
          method: 'POST' as const
        }
      )
    },

    async getProcessingStatus(id: string) {
      return $fetch<ProcessingStatus>(
        `/api/documents/${id}/processing-status`,
        {
          ...defaultOptions,
          method: 'GET',
          credentials: 'include'
        }
      )
    },

    // Document sections
    async getDocumentOverview(id: string) {
      return await $fetch<DocumentOverview>(
        `/api/documents/${id}/overview`,
        defaultOptions
      )
    },

    async getDocumentPerformance(id: string) {
      return await $fetch<DocumentPerformance>(
        `/api/documents/${id}/performance`,
        defaultOptions
      )
    },

    async updateSectionText(id: string, section: string, text: string) {
      return await $fetch(`/api/documents/${id}/section_text`, {
        ...defaultOptions,
        method: 'PUT' as const,
        body: { text, section }
      })
    },

    async updateSectionDisplay(id: string, section: string, status: boolean) {
      return await $fetch(`/api/documents/${id}/section_display`, {
        ...defaultOptions,
        method: 'PUT' as const,
        body: { status, section }
      })
    },

    // Keyword placements
    async createKeywordPlacement(documentId: string, data: KeywordPlacement) {
      return await $fetch(`/api/documents/${documentId}/keyword_placements`, {
        ...defaultOptions,
        method: 'POST' as const,
        body: data
      })
    },

    async deleteKeywordPlacement(placementId: string) {
      return await $fetch(`/api/documents/keyword_placements/${placementId}`, {
        ...defaultOptions,
        method: 'DELETE' as const
      })
    },

    // Scoring
    async updateScoring(id: string, scoreValues: number[]) {
      return await $fetch(`/api/documents/${id}/metadata`, {
        ...defaultOptions,
        method: 'PUT' as const,
        body: { scoreValues }
      })
    },

    // Auth
    async login(email: string, password: string) {
      return await $fetch<{ access_token: string }>('/api/login', {
        ...defaultOptions,
        method: 'POST' as const,
        body: { email, password }
      })
    },

    async logout() {
      return await $fetch<{ message: string }>('/api/logout', {
        ...defaultOptions,
        method: 'POST' as const
      })
    }
  }

  return api
}

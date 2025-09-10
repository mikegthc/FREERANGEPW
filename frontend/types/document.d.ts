export interface DocumentListingItem {
  id: string
  title: string
  url: string | null
  focus_keyword: string
  created_by_name: string | null
  tracked_page_url: string | null
  page_type: string
  country: string
  language: string
  created_at: string
  tenant_id: number
  description: string | null
  status: string
  priority: number | null
  brief_metadata: Record<string, any>
  is_deleted: boolean
}

export interface Document {
  id: string
  title: string
  url: string | null
  focus_keyword: string
  page_type: string
  country: string
  language: string
  created_at: string
  tenant_id: number
  description: string
  status: string
  priority: number
  brief_metadata: {
    competitors?: string[]
    completed_at?: string
    serp_results?: number
    content_goals?: string[]
    target_region?: string
    market_segment?: string
    processing_time?: number
    target_audience?: string
    created_by_name?: string
  }
  is_deleted: boolean
}

export interface DocumentList {
  items: Document[]
  skip: number
  limit: number
  total: number
}

export interface DocumentItem extends Document {}

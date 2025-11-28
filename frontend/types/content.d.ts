export interface ContentDocument {
  id: number
  brief_id: number
  tenant_id: number
  page_snapshot_id: number
  title: string
  description?: string
  status: string
  focus_keyword: string
  country: string
  language: string
  created_at: string
  updated_at: string
  created_by_id: number
  updateed_by_id: number
  created_by_name: string
  tracked_page_url: string
}

export interface ContentDocumentList {
  items: ContentDocument[]
  skip: number
  limit: number
  total: number
}

export interface ContentBlock {
  position: string
  type: string
  level: number | null
  content: string
  id: number
  target_type: string | null
  target_id: number | null
  created_at: string
  updated_at: string
}

export interface ContentMetadata {
  title: string
  description: string
}

export interface SharedDocument {
  id: number
  email: string
  created_at: string
}

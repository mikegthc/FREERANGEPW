export interface MasterDocument {
  id: number
  type:
    | 'content_optimization'
    | 'keyword_analysis'
    | 'competitor_analysis'
    | 'brief'
  tenant_id: number
  project_id: number | null
  title: string
  description: string | null
  status: string
  focus_keyword: string
  is_deleted: boolean
  created_at: string
  updated_at: string
  created_by_id: number
  updated_by_id: number | null
  created_by_name: string
  brief_id: number | null
  page_snapshot_id: number | null
  country: string
  language: string
  tracked_page_url: string | null
}

export interface MasterDocumentList {
  items: MasterDocument[]
  skip: number
  limit: number
  total: number
}

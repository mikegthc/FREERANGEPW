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

interface KeywordData {
  document_id: number
  volume: number
  keyword: string
  score: number
  suggested: boolean
  ai_suggested: boolean
  id: number
  kd: number
  intents: string[]
  values: number[]
  cosine_similarity?: number
  gap?: boolean
  source?: string
  intent_score?: number
  opportunity_label?: string
  opportunity_score?: number
  rankability_label?: string
  rankability_score?: number
  strategic_fit_label?: string
  strategic_fit_score?: number
  is_temporary?: boolean
  is_loading?: boolean
}

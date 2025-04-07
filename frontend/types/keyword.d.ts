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
} 
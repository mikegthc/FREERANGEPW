declare interface DocumentKeywordAnalysis {
  section_text: string
  display: boolean
  keyword_number_1?: boolean
  keyword_suggestions: KeywordSuggestion
  keyword_placement_suggestions: KeywordPacementHeading[]
}

declare interface KeywordPacementHeading {
  heading_id: number
  text: string
  type: string
  suggestions: KeywordPacementHeadingSuggestion[]
}

declare interface KeywordPacementHeadingSuggestion {
  suggestion: string
  number: number
  keyword_id: number
  manual: boolean
  placement_id: number
}

declare interface KeywordSuggestion {
  competitors: Competitor[]
  data: KeywordData[]
}

declare interface KeywordData {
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
}

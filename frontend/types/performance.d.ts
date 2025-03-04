declare interface DocumentPerformance {
  section_text: string
  display: boolean
  metrics: DocumentPerformanceMetrics[]
  insights: string
  ai_insights?: string
}

declare interface DocumentPerformanceMetrics {
  month: string
  clicks: number
  impressions: number
  ctr: string
  avg_positions: string
}

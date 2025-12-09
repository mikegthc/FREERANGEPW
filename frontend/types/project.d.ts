declare interface Project {
  id: number
  title: string
  description: string
  created_at: string
  updated_at: string
  document_histogram: DocumentHistogramData[]
}

declare interface DocumentHistogramData {
  document_type: string
  count: number
}

declare interface ProjectsList {
  items: Project[]
  skip: number
  limit: number
  total: number
}

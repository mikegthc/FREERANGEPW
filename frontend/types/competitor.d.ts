declare interface DocumenCompetitorAnalysis {
  section_text: string
  display: boolean
  domestic_is_first?: boolean
  competitors: Competitor[]
}

declare interface Competitor {
  document_id: string
  domestic: boolean
  scraped_id: number
  position: number
  number: number
  page_type?: string
  id: string
  markdown_content: string
  title: string
  internal_links: number
  heading_structure?: string | any[]
  page_metadata: PageMetadata
  meta_description: string
  external_links: number
  last_modified: string
  faqs: string
  faq_count?: number
  key_findings: string
  date_created: string
  cta_position: string
  word_count: number
  name: string
  ranking: number
  images: string
  image_count?: number
  url: string
  tables: string
  table_count?: number
  ai_insights?: string
}

declare interface PageMetadata {
  url: string
  title: string
  rights: string
  robots: string
  contact: string
  ogType: string // Mapped "og:type" to camelCase as "ogType"
  keywords: string
  language: string
  viewport: string
  sourceURL: string
  compatible: string
  ogSiteName: string // Mapped "og:site_name" to "ogSiteName"
  statusCode: number
  description: string
  twitterCard: string // Mapped "twitter:card" to camelCase as "twitterCard"
  revisitAfter: string // Mapped "revisit-after" to camelCase as "revisitAfter"
  ogLocaleAlternate: string[]
  appleMobileWebAppTitle: string // Mapped "apple-mobile-web-app-title" to camelCase
  appleMobileWebAppCapable: string // Mapped "apple-mobile-web-app-capable" to camelCase
  appleMobileWebAppStatusBarStyle: string // Mapped "apple-mobile-web-app-status-bar-style" to camelCase
}

declare interface CompetitorAccordionOpenStates {
  kf: boolean
  headlines: boolean
  faq: boolean
  images: boolean
  tables: boolean
}

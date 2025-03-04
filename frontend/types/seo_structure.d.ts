declare interface DocumentSEOStructure {
  display: boolean
  section_text: string
  headlines: SEOStructureHeadline[]
  wc: number
  social: SEOStructureSocial
  indexability: SEOStructureIndexability
  meta: SEOStructureMeta
  cta: number
  images: SEOStructureImage[]
  infographics: SEOStructureInfographic[]
  external_links: SEOStructureLink[]
  internal_links: SEOStructureLink[]
  links: SEOStructureLink[]
}

declare interface SEOStructureHeadline {
  type: string
  text: string
}

declare interface SEOStructureSocial {
  og_title: string
  og_description: string
  og_type: string
  og_image: string
  og_url: string
  og_site_name: string
}

declare interface SEOStructureIndexability {
  canonical_url: string
  robots_txt: string
  robots_meta_tag: string
  x_robots_tag: string
  sitemap_check: boolean
  sitemaps: string[]
  published_date: string
  modified_date: string
}

declare interface SEOStructureMeta {
  title: string
  description: string
}

declare interface SEOStructureImage {
  alt: string
  title: string | null
  url: string
}

declare interface SEOStructureInfographic {
  image_url: string
}

declare interface SEOStructureLink {
  text: string
  url: string
  type: string
}

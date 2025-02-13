declare interface DocumentListingItem {
  id: string
  name: string
  url: string
  keyword: string
}

declare interface Document {
  _id: string
  name: string
  url: string
  keyword: string
  page_type: string
  country: string
  language: string
  creation_date: string
}

declare interface DocumentItem {
  _id: string
  url: string
  keyword: string
  page_type: string
  country: string
  language: string
}

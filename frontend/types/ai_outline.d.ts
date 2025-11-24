declare interface AiOutlineHeading {
  text: string
  level: number
  reason: string
  keywords_used: string[]
}

declare interface AiOutline {
  headings: AiOutlineHeading[]
}

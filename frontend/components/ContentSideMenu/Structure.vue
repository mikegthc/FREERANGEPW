<template>
  <div class="flex flex-col h-full">
    <div class="flex p-4 items-center gap-2 self-stretch border-b color-border">
      <LucideTextSelect class="w-4 h-4" />
      <span class="text-sm font-semibold flex-1">Structure</span>
      <button
        @click="emit('onClose')"
        class="p-2">
        <LucideX class="w-4 h-4" />
      </button>
    </div>
    <div class="flex p-4 flex-col items-start self-stretch overflow-auto">
      <!-- Number of words, headers, links-->
      <ContentSideMenuStructureNumbers
        :wordCount="wordCount"
        :headerCount="headerCount"
        :linkCount="linkCount"
        :suggestedWordCount="SUGGESTED_WORD_COUNT"
        :suggestedHeadlineCount="SUGGESTED_HEADLINE_COUNT"
        :suggestedLinkCount="SUGGESTED_LINK_COUNT" />

      <!-- Accordions for title, meta description, headlines, links -->

      <ContentSideMenuStructureTitle
        :titleIssues="titleIssues"
        :metaTitleLength="metaTitleLength"
        :suggestedTitleLength="SUGGESTED_TITLE_LENGTH" />
      <ContentSideMenuStructureMetaDescription
        :metaDescriptionIssues="metaDescriptionIssues"
        :metaDescriptionLength="metaDescriptionLength"
        :suggestedMetaDescriptionLength="SUGGESTED_META_DESCRIPTION_LENGTH" />
      <ContentSideMenuStructureHeadlines
        :headlinesIssues="headlinesIssues"
        :h1Length="h1Length"
        :headerCount="headerCount" />
      <ContentSideMenuStructureLinks
        :linksIssues="linksIssues"
        :internalLinkCount="internalLinkCount"
        :externalLinkCount="externalLinkCount"
        :suggestedInternalLinkCount="SUGGESTED_INTERNAL_LINK_COUNT"
        :suggestedExternalLinkCount="SUGGESTED_EXTERNAL_LINK_COUNT" />
    </div>
  </div>
</template>

<script lang="ts" setup>
import { LucideTextSelect, LucideX } from 'lucide-vue-next'
import { useContentStore } from '~/store/content'

const emit = defineEmits(['onClose'])

const contentStore = useContentStore()

const wordCount = ref(0)
const headerCount = ref(0)
const linkCount = ref(0)
const internalLinkCount = ref(0)
const externalLinkCount = ref(0)
const h1Length = ref(0)
const SUGGESTED_H1_LENGTH = 60
const SUGGESTED_WORD_COUNT = ref(0)
const SUGGESTED_HEADLINE_COUNT = ref(0)
const SUGGESTED_EXTERNAL_LINK_DENSITY = ref(0)
const SUGGESTED_INTERNAL_LINK_DENSITY = ref(0)
const SUGGESTED_EXTERNAL_LINK_COUNT = ref(0)
const SUGGESTED_INTERNAL_LINK_COUNT = ref(0)

const metaTitleLength = ref(0)
const metaDescriptionLength = ref(0)

const calculateSuggestedWordCount = () => {
  const competitors = contentStore.competitorAnalysis?.competitors ?? []

  if (competitors.length === 0) {
    SUGGESTED_WORD_COUNT.value = 1600 // Default fallback value
    return
  }

  // Get word counts from each competitor
  const wordCounts = competitors
    .map((competitor) => competitor.word_count)
    .filter((count) => count > 0) // Filter out invalid counts

  if (wordCounts.length === 0) {
    SUGGESTED_WORD_COUNT.value = 1600 // Default fallback value if no valid counts
    return
  }

  // Calculate median
  const sorted = [...wordCounts].sort((a, b) => a - b)
  const mid = Math.floor(sorted.length / 2)
  if (sorted.length % 2 === 0) {
    // Even number of elements - average the two middle values
    SUGGESTED_WORD_COUNT.value = Math.round((sorted[mid - 1] + sorted[mid]) / 2)
  } else {
    // Odd number of elements - return the middle value
    SUGGESTED_WORD_COUNT.value = sorted[mid]
  }
}

const calculateSuggestedHeadlineCount = () => {
  const competitors = contentStore.competitorAnalysis?.competitors ?? []

  if (competitors.length === 0) {
    SUGGESTED_HEADLINE_COUNT.value = 20 // Default fallback value
    return
  }

  // Get heading counts from each competitor
  const headingCounts = competitors
    .map((competitor) => {
      // heading_structure can be an array or string
      if (Array.isArray(competitor.heading_structure)) {
        return competitor.heading_structure.length
      }
      return 0
    })
    .filter((count) => count > 0) // Filter out invalid counts

  if (headingCounts.length === 0) {
    SUGGESTED_HEADLINE_COUNT.value = 20 // Default fallback value if no valid counts
    return
  }

  // Calculate median
  const sorted = [...headingCounts].sort((a, b) => a - b)

  console.log(sorted)
  const mid = Math.floor(sorted.length / 2)
  if (sorted.length % 2 === 0) {
    // Even number of elements - average the two middle values
    SUGGESTED_HEADLINE_COUNT.value = Math.round(
      (sorted[mid - 1] + sorted[mid]) / 2
    )
  } else {
    // Odd number of elements - return the middle value
    SUGGESTED_HEADLINE_COUNT.value = sorted[mid]
  }
}

const calculateSuggestedExternalLinkDensity = () => {
  const competitors = contentStore.competitorAnalysis?.competitors ?? []
  if (competitors.length === 0) {
    SUGGESTED_EXTERNAL_LINK_DENSITY.value = 18 // Default fallback value
    return
  }

  // Get external link counts from each competitor
  const externalLinkDensities = competitors
    .map(
      (competitor) => (competitor.external_links / competitor.word_count) * 1000
    )
    .filter((count) => count > 0 && isFinite(count)) // Filter out invalid counts and NaN/Infinity

  if (externalLinkDensities.length === 0) {
    SUGGESTED_EXTERNAL_LINK_DENSITY.value = 1 // Default fallback value if no valid counts
    return
  }

  // Calculate median
  const sorted = [...externalLinkDensities].sort((a, b) => a - b)
  const mid = Math.floor(sorted.length / 2)

  if (sorted.length % 2 === 0) {
    // Even number of elements - average the two middle values
    SUGGESTED_EXTERNAL_LINK_DENSITY.value = Math.round(
      (sorted[mid - 1] + sorted[mid]) / 2
    )
  } else {
    // Odd number of elements - return the middle value
    SUGGESTED_EXTERNAL_LINK_DENSITY.value = sorted[mid]
  }
}

const calculateSuggestedInternalLinkDensity = () => {
  const competitors = contentStore.competitorAnalysis?.competitors ?? []
  if (competitors.length === 0) {
    SUGGESTED_INTERNAL_LINK_DENSITY.value = 18 // Default fallback value
    return
  }

  // Get internal link counts from each competitor
  const internalLinkDensities = competitors
    .map(
      (competitor) => (competitor.internal_links / competitor.word_count) * 1000
    )
    .filter((count) => count > 0 && isFinite(count)) // Filter out invalid counts and NaN/Infinity

  if (internalLinkDensities.length === 0) {
    SUGGESTED_INTERNAL_LINK_DENSITY.value = 18 // Default fallback value if no valid counts
    return
  }

  // Calculate median
  const sorted = [...internalLinkDensities].sort((a, b) => a - b)
  const mid = Math.floor(sorted.length / 2)

  if (sorted.length % 2 === 0) {
    // Even number of elements - average the two middle values
    SUGGESTED_INTERNAL_LINK_DENSITY.value = Math.round(
      (sorted[mid - 1] + sorted[mid]) / 2
    )
  } else {
    // Odd number of elements - return the middle value
    SUGGESTED_INTERNAL_LINK_DENSITY.value = sorted[mid]
  }
}

const calculateSuggestedLinkCounts = () => {
  SUGGESTED_EXTERNAL_LINK_COUNT.value = Math.round(
    (SUGGESTED_EXTERNAL_LINK_DENSITY.value * wordCount.value) / 1000
  )
  SUGGESTED_INTERNAL_LINK_COUNT.value = Math.round(
    (SUGGESTED_INTERNAL_LINK_DENSITY.value * wordCount.value) / 1000
  )
}

const checkKeywordsInMetaDescription = (
  description: string | null | undefined
): boolean => {
  if (!description) {
    return false
  }

  const lowerDescription = description.toLowerCase()

  // Check primary keyword (focus_keyword)
  const primaryKeyword = contentStore.document?.focus_keyword
  if (
    primaryKeyword &&
    lowerDescription.includes(primaryKeyword.toLowerCase())
  ) {
    return true
  }

  // Check other keywords from keyword analysis
  const keywords =
    contentStore.keywordsAnalysis?.keyword_suggestions?.data.filter(
      (item) => item.suggested === true
    ) ?? []
  for (const keywordData of keywords) {
    if (
      keywordData.keyword &&
      lowerDescription.includes(keywordData.keyword.toLowerCase())
    ) {
      return true
    }
  }

  return false
}

const SUGGESTED_LINK_COUNT = computed(() => {
  return (
    SUGGESTED_EXTERNAL_LINK_COUNT.value + SUGGESTED_INTERNAL_LINK_COUNT.value
  )
})

const SUGGESTED_TITLE_LENGTH = [50, 60]
const SUGGESTED_META_DESCRIPTION_LENGTH = [150, 160]

onMounted(() => {
  calculateSuggestedWordCount()
  calculateSuggestedHeadlineCount()
  calculateSuggestedExternalLinkDensity()
  calculateSuggestedInternalLinkDensity()
  calculateIssues()
})

const isIssuesCalculated = ref(false)

const titleIssues = reactive({
  primary_keyword_exist: false,
  title_length: false
})

const metaDescriptionIssues = reactive({
  primary_keyword_exist: false,
  meta_description_length: false
})

const headlinesIssues = reactive({
  one_h1: false,
  primary_keyword_in_h1: false,
  different_h1: false,
  h1_length: false,
  question_in_headlines: false,
  number_of_headlines: false
})

const linksIssues = reactive({
  internal_link_count: false,
  external_link_count: false
})

const calculateIssues = () => {
  const editor = document.getElementById('tiptap_editor')
  const text = editor?.textContent ?? ''
  const trimmed = text.trim()
  wordCount.value = trimmed ? trimmed.split(/\s+/).length : 0

  // Calculate suggested link counts based on current word count
  calculateSuggestedLinkCounts()

  // Count headings from editor DOM
  const headings = editor?.querySelectorAll('h1, h2, h3, h4, h5, h6') ?? []
  headerCount.value = headings.length

  h1Length.value = editor?.querySelector('h1')?.textContent?.length ?? 0

  headlinesIssues.one_h1 = h1Length.value > 0

  headlinesIssues.primary_keyword_in_h1 =
    editor
      ?.querySelector('h1')
      ?.textContent?.includes(contentStore.document?.focus_keyword ?? '') ??
    false

  headlinesIssues.different_h1 =
    editor?.querySelector('h1')?.textContent !==
    contentStore.contentMetadata?.title

  headlinesIssues.h1_length = h1Length.value <= SUGGESTED_H1_LENGTH

  headlinesIssues.question_in_headlines = doesAnyHeadlineHasQuestion(editor)

  headlinesIssues.number_of_headlines =
    headerCount.value === SUGGESTED_HEADLINE_COUNT.value

  // Separate internal and external links
  const allLinks = editor?.querySelectorAll('a') ?? []
  let internalCount = 0
  let externalCount = 0

  // Get base domain from document URL
  const documentUrl = contentStore.document?.tracked_page_url
  let baseDomain = ''

  if (documentUrl) {
    try {
      const url = new URL(documentUrl)
      baseDomain = url.hostname.replace(/^www\./, '')
    } catch (e) {
      console.warn('Failed to parse document URL:', documentUrl)
    }
  }

  allLinks.forEach((link) => {
    const rawHref = link.getAttribute('href')
    const href = rawHref ? rawHref.trim() : ''
    if (!href) return

    const lowerHref = href.toLowerCase()

    // Ignore mailto:, tel:, javascript:, in-page anchors, and empty/invalid hrefs
    if (
      lowerHref === '#' ||
      lowerHref.startsWith('#') ||
      lowerHref.startsWith('mailto:') ||
      lowerHref.startsWith('tel:') ||
      lowerHref.startsWith('javascript:')
    ) {
      return
    }

    // Normalize protocol-relative URLs
    let normalizedHref = href
    if (href.startsWith('//')) {
      normalizedHref = 'https:' + href
    }

    // Relative path => internal
    if (normalizedHref.startsWith('/')) {
      internalCount++
      return
    }

    // Absolute URL => check domain
    if (
      normalizedHref.startsWith('http://') ||
      normalizedHref.startsWith('https://')
    ) {
      try {
        const linkUrl = new URL(normalizedHref)
        const linkDomain = linkUrl.hostname.replace(/^www\./, '')
        if (baseDomain && linkDomain === baseDomain) {
          internalCount++
        } else {
          externalCount++
        }
      } catch (e) {
        // Invalid absolute URL — ignore
        return
      }
      return
    }

    // Other schemes (e.g., ftp:, data:, etc.) — ignore
    return
  })

  internalLinkCount.value = internalCount
  externalLinkCount.value = externalCount
  linkCount.value = internalCount + externalCount

  metaTitleLength.value = contentStore.contentMetadata?.title?.length ?? 0
  metaDescriptionLength.value =
    contentStore.contentMetadata?.description?.length ?? 0

  titleIssues.primary_keyword_exist =
    contentStore.contentMetadata?.title?.includes(
      contentStore.document?.focus_keyword ?? ''
    ) ?? false

  titleIssues.title_length =
    metaTitleLength.value >= SUGGESTED_TITLE_LENGTH[0] &&
    metaTitleLength.value <= SUGGESTED_TITLE_LENGTH[1]

  metaDescriptionIssues.primary_keyword_exist = checkKeywordsInMetaDescription(
    contentStore.contentMetadata?.description
  )

  metaDescriptionIssues.meta_description_length =
    metaDescriptionLength.value >= SUGGESTED_META_DESCRIPTION_LENGTH[0] &&
    metaDescriptionLength.value <= SUGGESTED_META_DESCRIPTION_LENGTH[1]

  isIssuesCalculated.value = true

  linksIssues.internal_link_count =
    internalLinkCount.value === SUGGESTED_INTERNAL_LINK_COUNT.value

  linksIssues.external_link_count =
    externalLinkCount.value === SUGGESTED_EXTERNAL_LINK_COUNT.value
}

const doesAnyHeadlineHasQuestion = function (editor: HTMLElement | null) {
  if (!editor) return false
  // Select all heading elements h1 through h6
  const headings = editor?.querySelectorAll('h1, h2, h3, h4, h5, h6') ?? []

  // Check if any heading contains a question mark
  return Array.from(headings).some((h) => h.textContent.includes('?'))
}
</script>

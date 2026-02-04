import { defineStore } from 'pinia'
import { useContentStore } from './content'

/**
 * Calculate median of an array of numbers
 */
function calculateMedian(numbers: number[]): number {
  if (numbers.length === 0) return 0

  const sorted = [...numbers].sort((a, b) => a - b)
  const mid = Math.floor(sorted.length / 2)

  if (sorted.length % 2 === 0) {
    // Even number of elements - average the two middle values
    return (sorted[mid - 1] + sorted[mid]) / 2
  } else {
    // Odd number of elements - return the middle value
    return sorted[mid]
  }
}

export const useSeoStructureStore = defineStore('seoStructure', () => {
  const contentStore = useContentStore()

  // Constants
  const SUGGESTED_TITLE_LENGTH = [45, 60]
  const SUGGESTED_META_DESCRIPTION_LENGTH = [150, 160]
  const SUGGESTED_H1_LENGTH = 60

  // Suggested values based on competitor analysis
  const suggestedWordCount = ref(0)
  const suggestedWordCountMin = computed(() => {
    return Math.round(suggestedWordCount.value * 0.85)
  })
  const suggestedWordCountMax = computed(() => {
    return Math.round(suggestedWordCount.value * 1.15)
  })
  const suggestedHeadlineCount = ref(0)
  const suggestedHeadlineCountMin = ref(0)
  const suggestedHeadlineCountMax = ref(0)
  const suggestedHeadlineDensity = ref(0)
  const suggestedExternalLinkDensity = ref(0)
  const suggestedInternalLinkDensity = ref(0)
  const suggestedExternalLinkMinCount = ref(0)
  const suggestedExternalLinkMaxCount = ref(0)
  const suggestedInternalLinkMinCount = ref(0)
  const suggestedInternalLinkMaxCount = ref(0)
  // Content analysis state
  const wordCount = ref(0)
  const headerCount = ref(0)
  const linkCount = ref(0)
  const internalLinkCount = ref(0)
  const externalLinkCount = ref(0)
  const h1Length = ref(0)
  const metaTitleLength = ref(0)
  const metaDescriptionLength = ref(0)
  const headingWordCount = ref(0)
  const suggestedHeadingWordCountDensity = ref(0)
  const suggestedHeadingWordCountMin = ref(0)
  const suggestedHeadingWordCountMax = ref(0)

  // Issues state
  const titleIssues = reactive({
    primary_keyword_exist: false,
    title_length: false,
    suggested_keyword_exist: false
  })

  const metaDescriptionIssues = reactive({
    primary_keyword_exist: false,
    meta_description_length: false
  })

  const headlinesIssues = reactive({
    one_h1: false,
    primary_keyword_in_h1: false,
    suggested_keywords_exist_on_h1: false,
    different_h1: false,
    h1_length: false,
    question_in_headlines: false,
    focus_keywords_in_headings: false,
    number_of_headlines: false
  })

  const linksIssues = reactive({
    internal_link_count: false,
    external_link_count: false
  })

  const wordsIssues = reactive({
    word_count_in_range: false,
    headings_word_count_in_range: false
  })

  const isIssuesCalculated = ref(false)

  /**
   * Calculate suggested word count based on competitor median
   */
  const calculateSuggestedWordCount = () => {
    const competitors = contentStore.competitorAnalysis?.competitors ?? []

    if (competitors.length === 0) {
      suggestedWordCount.value = 1600 // Default fallback value
      return
    }

    // Get word counts from each competitor
    const wordCounts = competitors
      .map((competitor) => competitor.word_count)
      .filter((count) => count > 0) // Filter out invalid counts

    if (wordCounts.length === 0) {
      suggestedWordCount.value = 1600 // Default fallback value if no valid counts
      return
    }

    suggestedWordCount.value = calculateMedian(wordCounts)
  }

  /**
   * Calculate suggested headline count based on competitor median
   */
  const calculateSuggestedHeadlineDensity = () => {
    const competitors = contentStore.competitorAnalysis?.competitors ?? []

    if (competitors.length === 0) {
      suggestedHeadlineCount.value = 20 // Default fallback value
      suggestedHeadlineCountMin.value = 18
      suggestedHeadlineCountMax.value = 22
      return
    }

    // Get heading counts from each competitor
    const headingDensities = competitors
      .map((competitor) => {
        // heading_structure can be an array or string
        if (Array.isArray(competitor.heading_structure)) {
          return (
            (competitor.heading_structure.length / competitor.word_count) * 1000
          )
        }
        return 0
      })
      .filter((count) => count > 0) // Filter out invalid counts

    if (headingDensities.length === 0) {
      suggestedHeadlineCount.value = 20 // Default fallback value if no valid counts
      suggestedHeadlineCountMin.value = 18
      suggestedHeadlineCountMax.value = 22
      return
    }

    const median = calculateMedian(headingDensities)
    suggestedHeadlineDensity.value = median
  }

  /**
   * Calculate suggested heading word count density based on competitors
   */
  const calculateSuggestedHeadingWordCountDensity = () => {
    const competitors = contentStore.competitorAnalysis?.competitors ?? []
    const headingWordCountDensities: number[] = []

    competitors.forEach((competitor) => {
      let headingWords = 0

      if (Array.isArray(competitor.heading_structure)) {
        // If heading_structure is an array of HeadingItem objects
        competitor.heading_structure.forEach((heading: any) => {
          if (heading.text) {
            const text = heading.text.trim()
            if (text) {
              headingWords += text.split(/\s+/).length
            }
          }
        })
      } else if (typeof competitor.heading_structure === 'string') {
        // If heading_structure is a string like "H1: Title\nH2: Subtitle"
        const lines = competitor.heading_structure.split('\n')
        lines.forEach((line) => {
          // Extract text after "H1:", "H2:", etc.
          const match = line.match(/^H\d+:\s*(.+)$/)
          if (match && match[1]) {
            const text = match[1].trim()
            if (text) {
              headingWords += text.split(/\s+/).length
            }
          }
        })
      }

      if (headingWords > 0) {
        const headingWordCountDensity =
          (headingWords / competitor.word_count) * 1000
        headingWordCountDensities.push(headingWordCountDensity)
      }
    })

    if (headingWordCountDensities.length > 0) {
      // Calculate min and max from competitor data with some tolerance
      const median = calculateMedian(headingWordCountDensities)
      suggestedHeadingWordCountDensity.value = median
    }
  }

  /**
   * Calculate suggested external link density based on competitor median
   */
  const calculateSuggestedExternalLinkDensity = () => {
    const competitors = contentStore.competitorAnalysis?.competitors ?? []

    if (competitors.length === 0) {
      suggestedExternalLinkDensity.value = 0 // Default fallback value
      return
    }

    // Get external link densities from each competitor
    const externalLinkDensities = competitors
      .map(
        (competitor) =>
          (competitor.external_links / competitor.word_count) * 1000
      )
      .filter((density) => density > 0 && density < 50 && isFinite(density)) // Filter out invalid counts and NaN/Infinity

    if (externalLinkDensities.length === 0) {
      suggestedExternalLinkDensity.value = 0 // Default fallback value if no valid counts
      return
    }

    suggestedExternalLinkDensity.value = calculateMedian(externalLinkDensities)
  }

  /**
   * Calculate suggested internal link density based on competitor median
   */
  const calculateSuggestedInternalLinkDensity = () => {
    const competitors = contentStore.competitorAnalysis?.competitors ?? []

    if (competitors.length === 0) {
      suggestedInternalLinkDensity.value = 0 // Default fallback value
      return
    }

    // Get internal link densities from each competitor
    const internalLinkDensities = competitors
      .map(
        (competitor) =>
          (competitor.internal_links / competitor.word_count) * 1000
      )
      .filter((density) => density > 0 && density < 50 && isFinite(density)) // Filter out invalid counts and NaN/Infinity

    if (internalLinkDensities.length === 0) {
      suggestedInternalLinkDensity.value = 0 // Default fallback value if no valid counts
      return
    }

    suggestedInternalLinkDensity.value = calculateMedian(internalLinkDensities)
  }

  /**
   * Calculate suggested heading word count based on current word count
   */
  const calculateSuggestedHeadingWordCounts = (wordCount: number) => {
    const minPercent = 0.85 // 85% of median as minimum
    const maxPercent = 1.15 // 115% of median as maximum

    suggestedHeadingWordCountMin.value = Math.round(
      (suggestedHeadingWordCountDensity.value * wordCount * minPercent) / 1000
    )
    suggestedHeadingWordCountMax.value = Math.round(
      (suggestedHeadingWordCountDensity.value * wordCount * maxPercent) / 1000
    )
  }

  /**
   * Calculate suggested link counts based on current word count and densities
   */
  const calculateSuggestedLinkCounts = (wordCount: number) => {
    const minPercent = 0.85 // 85% of median as minimum
    const maxPercent = 1.15 // 115% of median as maximum

    suggestedExternalLinkMinCount.value = Math.round(
      (suggestedExternalLinkDensity.value > 0
        ? suggestedExternalLinkDensity.value * minPercent
        : 1) *
        (wordCount / 1000)
    )

    suggestedExternalLinkMaxCount.value = Math.round(
      (suggestedExternalLinkDensity.value > 0
        ? suggestedExternalLinkDensity.value * maxPercent
        : 3) *
        (wordCount / 1000)
    )

    suggestedInternalLinkMinCount.value = Math.round(
      (suggestedInternalLinkDensity.value > 0
        ? suggestedInternalLinkDensity.value * minPercent
        : 4) *
        (wordCount / 1000)
    )

    suggestedInternalLinkMaxCount.value = Math.round(
      (suggestedInternalLinkDensity.value > 0
        ? suggestedInternalLinkDensity.value * maxPercent
        : 8) *
        (wordCount / 1000)
    )
  }

  /**
   * Calculate suggested headline count based on current word count
   */
  const calculateSuggestedHeadlineCount = (wordCount: number) => {
    const minPercent = 0.85 // 85% of median as minimum
    const maxPercent = 1.15 // 115% of median as maximum

    const suggestedHeadlineCountValue =
      (suggestedHeadlineDensity.value * wordCount) / 1000

    suggestedHeadlineCount.value = Math.round(suggestedHeadlineCountValue)

    suggestedHeadlineCountMin.value = Math.round(
      suggestedHeadlineCountValue * minPercent
    )
    suggestedHeadlineCountMax.value = Math.round(
      suggestedHeadlineCountValue * maxPercent
    )
  }

  /**
   * Check if keywords exist in meta description
   * Checks both primary keyword and suggested keywords from keyword analysis
   */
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

  /**
   * Check if keywords exist in title
   */
  const checkKeywordsInTitle = (title: string | null | undefined): boolean => {
    if (!title) return false
    const lowerTitle = title.toLowerCase()

    const keywords =
      contentStore.keywordsAnalysis?.keyword_suggestions?.data.filter(
        (item) => item.suggested === true
      ) ?? []
    for (const keywordData of keywords) {
      if (
        keywordData.keyword &&
        lowerTitle.includes(keywordData.keyword.toLowerCase())
      ) {
        return true
      }
    }

    return false
  }

  /**
   * Check if any headline contains a question mark
   */
  const doesAnyHeadlineHasQuestion = (editor: HTMLElement | null): boolean => {
    if (!editor) return false
    // Select all heading elements h1 through h6
    const headings = editor?.querySelectorAll('h1, h2, h3, h4, h5, h6') ?? []

    // Check if any heading contains a question mark
    return Array.from(headings).some(
      (h) => h.textContent?.includes('?') ?? false
    )
  }

  /**
   * Check if focus/related keywords are present in H1
   */
  const checkKeywordsInH1 = (editor: HTMLElement | null): boolean => {
    if (!editor) return false
    const h1 = editor.querySelector('h1')
    const h1Text = h1?.textContent ?? ''

    const keywords =
      contentStore.keywordsAnalysis?.keyword_suggestions?.data.filter(
        (item) => item.suggested === true
      ) ?? []

    for (const keywordData of keywords) {
      if (
        keywordData.keyword &&
        h1Text.toLowerCase().includes(keywordData.keyword.toLowerCase())
      ) {
        return true
      }
    }

    return false
  }

  /**
   * Check if focus/related keywords are present in H2-H6 headings
   */
  const checkKeywordsInHeadings = (editor: HTMLElement | null): boolean => {
    if (!editor) return false

    // Select only H2-H6 headings (excluding H1)
    const headings = editor.querySelectorAll('h2, h3, h4, h5, h6') ?? []
    if (headings.length === 0) return false

    const focusKeyword = contentStore.document?.focus_keyword ?? ''
    const lowerFocusKeyword = focusKeyword.toLowerCase()

    // Check if focus keyword is in any H2-H6 heading
    if (focusKeyword) {
      const hasFocusKeyword = Array.from(headings).some((heading) => {
        const text = heading.textContent ?? ''
        return text.toLowerCase().includes(lowerFocusKeyword)
      })
      if (hasFocusKeyword) return true
    }

    // Check other keywords from keyword analysis
    const keywords =
      contentStore.keywordsAnalysis?.keyword_suggestions?.data.filter(
        (item) => item.suggested === true
      ) ?? []

    for (const keywordData of keywords) {
      if (!keywordData.keyword) continue
      const lowerKeyword = keywordData.keyword.toLowerCase()
      const hasKeyword = Array.from(headings).some((heading) => {
        const text = heading.textContent ?? ''
        return text.toLowerCase().includes(lowerKeyword)
      })
      if (hasKeyword) return true
    }

    return false
  }

  /**
   * Extract base domain from URL
   */
  const extractBaseDomain = (url: string | null | undefined): string => {
    if (!url) return ''

    try {
      const urlObj = new URL(url)
      return urlObj.hostname.replace(/^www\./, '')
    } catch (e) {
      console.warn('Failed to parse document URL:', url)
      return ''
    }
  }

  /**
   * Classify link as internal or external
   */
  const classifyLink = (
    href: string,
    baseDomain: string
  ): 'internal' | 'external' | 'invalid' => {
    if (!href) return 'invalid'

    const lowerHref = href.toLowerCase()

    // Ignore mailto:, tel:, javascript:, in-page anchors, and empty/invalid hrefs
    if (
      lowerHref === '#' ||
      lowerHref.startsWith('#') ||
      lowerHref.startsWith('mailto:') ||
      lowerHref.startsWith('tel:') ||
      lowerHref.startsWith('javascript:')
    ) {
      return 'invalid'
    }

    // Normalize protocol-relative URLs
    let normalizedHref = href
    if (href.startsWith('//')) {
      normalizedHref = 'https:' + href
    }

    // Relative path => internal
    if (normalizedHref.startsWith('/')) {
      return 'internal'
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
          return 'internal'
        } else {
          return 'external'
        }
      } catch (e) {
        // Invalid absolute URL — ignore
        return 'invalid'
      }
    }

    // Other schemes (e.g., ftp:, data:, etc.) — ignore
    return 'invalid'
  }

  /**
   * Calculate word count from editor text
   */
  const calculateWordCount = (editor: HTMLElement | null): number => {
    if (!editor) return 0
    const text = editor.textContent ?? ''
    const trimmed = text.trim()
    return trimmed ? trimmed.split(/\s+/).length : 0
  }

  /**
   * Calculate header count from editor
   */
  const calculateHeaderCount = (editor: HTMLElement | null): number => {
    if (!editor) return 0
    const headings = editor.querySelectorAll('h1, h2, h3, h4, h5, h6') ?? []
    return headings.length
  }

  /**
   * Calculate H1 length from editor
   */
  const calculateH1Length = (editor: HTMLElement | null): number => {
    if (!editor) return 0
    return editor.querySelector('h1')?.textContent?.length ?? 0
  }

  /**
   * Calculate heading word count from editor
   */
  const calculateHeadingWordCount = (editor: HTMLElement | null): number => {
    if (!editor) return 0
    const headings = editor.querySelectorAll('h1, h2, h3, h4, h5, h6') ?? []
    let totalWords = 0

    headings.forEach((heading) => {
      const text = heading.textContent ?? ''
      const trimmed = text.trim()
      if (trimmed) {
        totalWords += trimmed.split(/\s+/).length
      }
    })

    return totalWords
  }

  /**
   * Calculate link counts from editor
   */
  const calculateLinkCounts = (editor: HTMLElement | null) => {
    if (!editor) {
      internalLinkCount.value = 0
      externalLinkCount.value = 0
      linkCount.value = 0
      return
    }

    const allLinks = editor.querySelectorAll('a') ?? []
    let internalCount = 0
    let externalCount = 0

    // Get base domain from document URL
    const documentUrl = contentStore.document?.tracked_page_url
    const baseDomain = extractBaseDomain(documentUrl)

    allLinks.forEach((link) => {
      const rawHref = link.getAttribute('href')
      const href = rawHref ? rawHref.trim() : ''
      const linkType = classifyLink(href, baseDomain)

      if (linkType === 'internal') {
        internalCount++
      } else if (linkType === 'external') {
        externalCount++
      }
    })

    internalLinkCount.value = internalCount
    externalLinkCount.value = externalCount
    linkCount.value = internalCount + externalCount
  }

  /**
   * Calculate meta title and description lengths
   */
  const calculateMetaLengths = () => {
    metaTitleLength.value = contentStore.contentMetadata?.title?.length ?? 0
    metaDescriptionLength.value =
      contentStore.contentMetadata?.description?.length ?? 0
  }

  /**
   * Calculate title issues
   */
  const calculateTitleIssues = () => {
    const title = contentStore.contentMetadata?.title ?? ''
    const focusKeyword = contentStore.document?.focus_keyword ?? ''

    titleIssues.primary_keyword_exist = title
      .toLowerCase()
      .includes(focusKeyword.toLowerCase())

    titleIssues.title_length =
      metaTitleLength.value >= SUGGESTED_TITLE_LENGTH[0] - 2 &&
      metaTitleLength.value <= SUGGESTED_TITLE_LENGTH[1] + 2

    titleIssues.suggested_keyword_exist = checkKeywordsInTitle(
      contentStore.contentMetadata?.title
    )
  }

  /**
   * Calculate meta description issues
   */
  const calculateMetaDescriptionIssues = () => {
    metaDescriptionIssues.primary_keyword_exist =
      checkKeywordsInMetaDescription(contentStore.contentMetadata?.description)
    metaDescriptionIssues.meta_description_length =
      metaDescriptionLength.value >= SUGGESTED_META_DESCRIPTION_LENGTH[0] - 2 &&
      metaDescriptionLength.value <= SUGGESTED_META_DESCRIPTION_LENGTH[1] + 2
  }

  /**
   * Calculate headline issues
   */
  const calculateHeadlineIssues = (editor: HTMLElement | null) => {
    if (!editor) {
      headlinesIssues.one_h1 = false
      headlinesIssues.primary_keyword_in_h1 = false
      headlinesIssues.suggested_keywords_exist_on_h1 = false
      headlinesIssues.different_h1 = false
      headlinesIssues.h1_length = false
      headlinesIssues.question_in_headlines = false
      headlinesIssues.focus_keywords_in_headings = false
      headlinesIssues.number_of_headlines = false
      return
    }

    const h1Element = editor.querySelector('h1')
    const h1Text = h1Element?.textContent.toLowerCase() ?? ''
    const focusKeyword =
      contentStore.document?.focus_keyword.toLowerCase() ?? ''
    const metaTitle = contentStore.contentMetadata?.title.toLowerCase() ?? ''

    headlinesIssues.one_h1 = h1Length.value > 0
    headlinesIssues.primary_keyword_in_h1 = h1Text.includes(focusKeyword)
    headlinesIssues.suggested_keywords_exist_on_h1 = checkKeywordsInH1(editor)
    headlinesIssues.different_h1 = h1Text !== metaTitle
    headlinesIssues.h1_length = h1Length.value <= SUGGESTED_H1_LENGTH + 2
    headlinesIssues.question_in_headlines = doesAnyHeadlineHasQuestion(editor)
    headlinesIssues.focus_keywords_in_headings = checkKeywordsInHeadings(editor)
    headlinesIssues.number_of_headlines =
      headerCount.value >= suggestedHeadlineCountMin.value &&
      headerCount.value <= suggestedHeadlineCountMax.value
  }

  /**
   * Calculate link issues
   */
  const calculateLinkIssues = () => {
    linksIssues.internal_link_count =
      internalLinkCount.value >= suggestedInternalLinkMinCount.value &&
      internalLinkCount.value <= suggestedInternalLinkMaxCount.value
    linksIssues.external_link_count =
      externalLinkCount.value >= suggestedExternalLinkMinCount.value &&
      externalLinkCount.value <= suggestedExternalLinkMaxCount.value
  }

  /**
   * Calculate word issues
   */
  const calculateWordIssues = (editor: HTMLElement | null) => {
    if (!editor) {
      wordsIssues.word_count_in_range = false
      wordsIssues.headings_word_count_in_range = false
      return
    }

    // Calculate heading word count
    headingWordCount.value = calculateHeadingWordCount(editor)

    // Issue 1: Current total word count is greater than suggested wordcount
    // This is an issue (should be false when wordCount > suggestedWordCount)
    wordsIssues.word_count_in_range =
      wordCount.value >= suggestedWordCountMin.value &&
      wordCount.value <= suggestedWordCountMax.value

    // Issue 2: Current word count of the headings are in suggested range
    // This is good (should be true when in range)
    wordsIssues.headings_word_count_in_range =
      headingWordCount.value >= suggestedHeadingWordCountMin.value &&
      headingWordCount.value <= suggestedHeadingWordCountMax.value
  }

  /**
   * Calculate all issues from editor
   */
  const calculateIssues = (editorId: string = 'tiptap_editor') => {
    // Reset calculation status
    isIssuesCalculated.value = false

    const editor = document.getElementById(editorId) as HTMLElement | null

    // Calculate content metrics
    wordCount.value = calculateWordCount(editor)
    headerCount.value = calculateHeaderCount(editor)
    h1Length.value = calculateH1Length(editor)

    // Calculate suggested heading word count
    calculateSuggestedHeadingWordCounts(wordCount.value)

    // Calculate suggested link counts based on current word count
    calculateSuggestedLinkCounts(wordCount.value)

    // Calculate suggested headline count based on current word count
    calculateSuggestedHeadlineCount(wordCount.value)

    // Calculate link counts
    calculateLinkCounts(editor)

    // Calculate meta lengths
    calculateMetaLengths()

    // Calculate headline issues
    calculateHeadlineIssues(editor)

    // Calculate title issues
    calculateTitleIssues()

    // Calculate meta description issues
    calculateMetaDescriptionIssues()

    // Calculate link issues
    calculateLinkIssues()

    // Calculate word issues
    calculateWordIssues(editor)

    isIssuesCalculated.value = true
  }

  /**
   * Get suggested link count (computed)
   */
  const suggestedLinkCount = computed(() => {
    return (
      suggestedExternalLinkMinCount.value + suggestedInternalLinkMinCount.value
    )
  })

  /**
   * Calculate keyword densities and suggested counts
   */

  // Extended keyword data with ratio
  type KeywordDataWithRecomendedCount = KeywordData & {
    recomendedKeywordCount?: number
    keywords_in_editor?: number
  }

  const densityCalculatedKeywords = ref<KeywordDataWithRecomendedCount[]>([])

  /**
   * Get normalized editor text once (single DOM read).
   */
  const getEditorText = (): string => {
    const editor = document.getElementById('tiptap_editor')
    if (!editor) return ''

    const raw = editor.innerText ?? editor.textContent ?? ''
    if (!raw) return ''

    // Collapse all whitespace so word-boundary regexes work reliably
    return raw.replace(/\s+/g, ' ').trim()
  }

  /**
   * Count keyword occurrences in a string (word boundaries). No DOM access.
   */
  const countKeywordInText = (keyword: string, text: string): number => {
    if (!keyword || !text) return 0

    const escapedKeyword = keyword.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
    const regex = new RegExp(`\\b${escapedKeyword}\\b`, 'gi')
    const matches = text.match(regex)

    return matches ? matches.length : 0
  }

  /**
   * Public helper: count keyword in current editor content.
   */
  const countKeywordsEditor = (keyword: string) => {
    const text = getEditorText()
    return countKeywordInText(keyword, text)
  }

  /**
   * Calculate keyword densities and suggested counts.
   * Uses a single DOM read for performance.
   */
  const calculateKeywordDensitiesAndCounts = () => {
    const competitors = contentStore.competitorAnalysis?.competitors ?? []
    const competitorsWordDensity = competitors.map(
      (competitor) => competitor.word_count / 1000
    )

    const keywords =
      contentStore.keywordsAnalysis?.keyword_suggestions?.data ?? []

    const editorText = getEditorText()

    densityCalculatedKeywords.value = keywords.map((keyword) => {
      const densities = keyword.values.map((value, index) =>
        competitorsWordDensity[index] > 0
          ? value / competitorsWordDensity[index]
          : 0
      )

      const validDensities = densities.filter((d) => isFinite(d) && d > 0)
      const averageDensity =
        validDensities.length > 0
          ? validDensities.reduce((a, b) => a + b, 0) / validDensities.length
          : 0

      const keywordInEditorCount = countKeywordInText(
        keyword.keyword,
        editorText
      )
      const wordRatio = wordCount.value / 1000

      const keywordMaxLimit = wordCount.value * 0.002 // Word count * 0.2%

      const recomendedKeywordCount = Math.round(
        Math.min(averageDensity * wordRatio, keywordMaxLimit)
      )

      return {
        ...keyword,
        keywords_in_editor: keywordInEditorCount,
        recomendedKeywordCount
      }
    })
  }

  const removeDensityCalculatedKeyword = (keywordId: number) => {
    densityCalculatedKeywords.value = densityCalculatedKeywords.value.filter(
      (keyword) => keyword.id !== keywordId
    )
  }

  /**
   * Initialize all calculations based on competitor analysis
   */
  const initializeCalculations = () => {
    calculateSuggestedWordCount()
    calculateSuggestedHeadlineDensity()
    calculateSuggestedExternalLinkDensity()
    calculateSuggestedInternalLinkDensity()
    calculateSuggestedHeadingWordCountDensity()
  }

  return {
    // Constants
    SUGGESTED_TITLE_LENGTH,
    SUGGESTED_META_DESCRIPTION_LENGTH,
    SUGGESTED_H1_LENGTH,

    // Suggested values state
    suggestedWordCount,
    suggestedWordCountMin,
    suggestedWordCountMax,
    suggestedHeadingWordCountDensity,
    suggestedHeadingWordCountMin,
    suggestedHeadingWordCountMax,
    suggestedHeadlineCount,
    suggestedHeadlineCountMin,
    suggestedHeadlineCountMax,
    suggestedExternalLinkDensity,
    suggestedInternalLinkDensity,
    suggestedExternalLinkMinCount,
    suggestedExternalLinkMaxCount,
    suggestedInternalLinkMinCount,
    suggestedInternalLinkMaxCount,
    suggestedLinkCount,

    // Content analysis state
    wordCount,
    headerCount,
    linkCount,
    internalLinkCount,
    externalLinkCount,
    h1Length,
    metaTitleLength,
    metaDescriptionLength,
    headingWordCount,

    // Issues state
    titleIssues,
    metaDescriptionIssues,
    headlinesIssues,
    linksIssues,
    wordsIssues,
    isIssuesCalculated,

    // Keywords density computed
    densityCalculatedKeywords,

    // Calculation actions
    calculateSuggestedWordCount,
    calculateSuggestedHeadlineDensity,
    calculateSuggestedExternalLinkDensity,
    calculateSuggestedInternalLinkDensity,
    calculateSuggestedLinkCounts,
    calculateSuggestedHeadlineCount,
    checkKeywordsInMetaDescription,
    calculateIssues,
    calculateKeywordDensitiesAndCounts,
    removeDensityCalculatedKeyword,
    initializeCalculations,
    calculateMetaLengths,
    calculateTitleIssues,
    calculateMetaDescriptionIssues
  }
})

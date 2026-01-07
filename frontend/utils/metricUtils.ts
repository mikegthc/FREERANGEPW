/**
 * Interface for metric info with color and tooltip content
 */
export interface MetricInfo {
  color: string
  title: string
  description: string
}

/**
 * Get color, title, and description for keyword score based on thresholds
 * @param score - Keyword score (0-100)
 * @returns MetricInfo with color, title, and description
 */
export function getScoreInfo(score: number): MetricInfo {
  if (score >= 85) {
    return {
      color: 'text-green-900',
      title: 'Excellent Opportunity',
      description:
        'High-value keyword with strong potential. Highly recommended for primary content focus and SEO strategy.'
    }
  }
  if (score >= 70) {
    return {
      color: 'text-green-700',
      title: 'Strong Candidate',
      description:
        'Very good keyword choice with balanced metrics. Recommended for main content sections.'
    }
  }
  if (score >= 50) {
    return {
      color: 'text-green-600',
      title: 'Moderate Potential',
      description:
        'Average performance metrics. Suitable for supporting content and secondary focus.'
    }
  }
  if (score >= 30) {
    return {
      color: 'text-yellow-700',
      title: 'Basic Opportunity',
      description:
        'Limited potential but might work in specific contexts or long-tail strategy.'
    }
  }
  if (score >= 15) {
    return {
      color: 'text-orange-700',
      title: 'Supplementary Option',
      description:
        'Can be used as supporting keyword in very specific contexts.'
    }
  }
  return {
    color: 'text-red-800',
    title: 'Low Potential',
    description:
      'Very limited SEO value. Consider focusing on higher-scoring keywords.'
  }
}

/**
 * Get color, title, and description for keyword difficulty (KD)
 * Lower KD is better (easier to rank)
 * @param kd - Keyword Difficulty (0-100)
 * @returns MetricInfo with color, title, and description
 */
export function getKDInfo(kd: number): MetricInfo {
  if (kd <= 30) {
    return {
      color: 'var(--color-emerald-500)',
      title: 'Easy to Rank',
      description:
        'Low competition keyword. Excellent opportunity to achieve top rankings with moderate effort.'
    }
  }
  if (kd <= 60) {
    return {
      color: 'var(--color-yellow-500)',
      title: 'Moderate Difficulty',
      description:
        'Medium competition level. Requires quality content and solid SEO strategy to rank well.'
    }
  }
  return {
    color: 'var(--color-red-500)',
    title: 'Highly Competitive',
    description:
      'High competition keyword. Ranking will require significant effort, high-quality content, and strong backlink profile.'
  }
}

/**
 * Get color, title, and description for similarity percentage
 * Higher similarity is better
 * @param similarity - Similarity percentage (0-100)
 * @returns MetricInfo with color, title, and description
 */
export function getSimilarityInfo(similarity: number): MetricInfo {
  if (similarity >= 80) {
    return {
      color: 'var(--color-green-700)',
      title: 'Excellent Match',
      description:
        'This keyword is highly relevant to your content and target audience. Strong recommendation to include.'
    }
  }
  if (similarity >= 60) {
    return {
      color: 'var(--color-green-500)',
      title: 'Good Match',
      description:
        'This keyword shows strong relevance to your topic and would add value to your content.'
    }
  }
  if (similarity >= 40) {
    return {
      color: 'var(--color-orange-500)',
      title: 'Moderate Match',
      description:
        'This keyword has some relevance to your topic. Consider including if it fits naturally.'
    }
  }
  return {
    color: 'var(--color-red-500)',
    title: 'Weak Match',
    description:
      'This keyword has limited relevance to your topic. Use only if it serves a specific purpose.'
  }
}

/**
 * Get title and description for search intent
 * @param intent - Search intent type
 * @returns MetricInfo with title and description
 */
export function getIntentInfo(intent: string): {
  title: string
  description: string
} {
  const intentLower = intent.toLowerCase()

  if (intentLower === 'commercial') {
    return {
      title: 'Commercial',
      description: 'The user wants to investigate brands or services.'
    }
  }
  if (intentLower === 'navigational') {
    return {
      title: 'Navigational',
      description: 'The user wants to find a specific page or site.'
    }
  }
  if (intentLower === 'transactional') {
    return {
      title: 'Transactional',
      description: 'The user wants to complete an action (conversion).'
    }
  }
  if (intentLower === 'informational') {
    return {
      title: 'Informational',
      description: 'The user wants to find an answer to a specific question.'
    }
  }

  return {
    title: intent,
    description: 'Search intent type for this keyword.'
  }
}

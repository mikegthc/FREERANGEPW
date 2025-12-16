import { toast } from '~/components/ui/toast'

const truncate = (text: string, length: number) => {
  if (text.length > length) {
    return text.substring(0, length) + '...'
  } else {
    return text
  }
}

const getInitials = (name: string) => {
  return name
    .split(' ')
    .map((word) => word[0])
    .join('')
    .toUpperCase()
    .slice(0, 2)
}

type ScoreItem = {
  volume?: number | null
  kd?: number | null
  gap?: boolean
  intent_score: number
  cosine_similarity?: number | null
}

type ScoreWeights = {
  difficulty: number
  volume: number
  gap: number
  similarity: number
  intent: number
}

function getSearchVolumeScore(volume: number, maxVolume = 1000000) {
  if (volume <= 0) return 0 // Avoid log of zero or negative
  return (Math.log10(volume + 1) / Math.log10(maxVolume)) * 100
}

function getKDScore(kd: number | null | undefined) {
  if (kd == null || kd === 0) {
    return 0.5 * 100
  }

  const raw = 1 - kd / 100
  const clamped = Math.max(0, Math.min(1, raw)) // safety
  return clamped * 100
}

function getCalculatedScore(item: ScoreItem, scoreConstants: ScoreWeights) {
  let totalConstants = 0
  let scoreTotal = 0

  const kdScore = getKDScore(item.kd)
  scoreTotal += scoreConstants.difficulty * kdScore
  totalConstants += scoreConstants.difficulty


  if (item.volume !== null && item.volume !== undefined) {
    scoreTotal += scoreConstants.volume * getSearchVolumeScore(item.volume)
    totalConstants += scoreConstants.volume
  }

  const gapScore = item.gap ? 100 : 0
  scoreTotal += scoreConstants.gap * gapScore
  totalConstants += scoreConstants.gap

  if (item.intent_score !== null && item.intent_score !== undefined) {
    scoreTotal += scoreConstants.intent * item.intent_score * 100
    totalConstants += scoreConstants.intent
  }

  if (item.cosine_similarity !== null && item.cosine_similarity !== undefined) {
    scoreTotal += scoreConstants.similarity * item.cosine_similarity * 100
    totalConstants += scoreConstants.similarity
  }

  const score = totalConstants === 0 ? 0 : scoreTotal / totalConstants / 100

  return score
}

function getIDString(id: string, prefix: string) {
  return `${prefix}-${id.toString().padStart(2, '0')}`
}

const formatDateTime = (dateString: string): string => {
  if (!dateString) return ''

  try {
    const date = new Date(dateString)
    const months = [
      'Jan',
      'Feb',
      'Mar',
      'Apr',
      'May',
      'Jun',
      'Jul',
      'Aug',
      'Sep',
      'Oct',
      'Nov',
      'Dec'
    ]

    const month = months[date.getMonth()]
    const day = date.getDate()
    const year = date.getFullYear()

    let hours = date.getHours()
    const minutes = date.getMinutes()
    const ampm = hours >= 12 ? 'PM' : 'AM'
    hours = hours % 12
    hours = hours ? hours : 12 // the hour '0' should be '12'
    const minutesStr = minutes < 10 ? `0${minutes}` : minutes

    return `${month} ${day}, ${year}, ${hours}:${minutesStr} ${ampm}`
  } catch (e) {
    return dateString
  }
}

const formatRelativeTime = (dateString: string): string => {
  const now = new Date()
  const date = new Date(dateString)
  const diffInMs = now.getTime() - date.getTime()
  const diffInMinutes = Math.floor(diffInMs / (1000 * 60))
  const diffInHours = Math.floor(diffInMs / (1000 * 60 * 60))
  const diffInDays = Math.floor(diffInMs / (1000 * 60 * 60 * 24))

  if (diffInMinutes < 1) return 'just now'
  if (diffInMinutes < 60) return `${diffInMinutes} min. ago`
  if (diffInHours < 24)
    return `${diffInHours} hour${diffInHours > 1 ? 's' : ''} ago`
  if (diffInDays === 1) return 'yesterday'
  if (diffInDays < 7) return `${diffInDays} days ago`
  if (diffInDays < 14) return 'last week'
  return date.toLocaleDateString()
}

const copyToClipboard = async (text: string): Promise<void> => {
  if (!text || text.trim() === '') return
  await navigator.clipboard.writeText(text)
  toast({
    description: 'Copied to clipboard',
    variant: 'default'
  })
}

const removeHttpsFromUrl = (url?: string | null): string => {
  if (!url) return ''
  return url.replace(/^https?:\/\//i, '')
}

const formatAbbreviatedNumber = (volume: number, decimals = 1): string => {
  const formatWithDecimals = (value: number, suffix: string): string =>
    `${Number(value.toFixed(decimals))}${suffix}`

  if (volume >= 1000000) return formatWithDecimals(volume / 1000000, 'M')
  if (volume >= 1000) return formatWithDecimals(volume / 1000, 'K')
  return volume.toString()
}

export {
  truncate,
  getInitials,
  getCalculatedScore,
  getIDString,
  formatDateTime,
  formatRelativeTime,
  copyToClipboard,
  removeHttpsFromUrl,
  formatAbbreviatedNumber
}

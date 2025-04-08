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

function getSearchVolumeScore(volume: number, maxVolume = 1000000) {
  if (volume <= 0) return 0 // Avoid log of zero or negative
  return (Math.log10(volume + 1) / Math.log10(maxVolume)) * 100
}

function getKDScore(kd: number) {
  return (1 - kd / 100) * 100
}

function getCalculatedScore(item, scoreConstants, debug = false) {
  const total =
    (scoreConstants.difficulty +
      scoreConstants.volume +
      scoreConstants.gap +
      scoreConstants.similarity +
      scoreConstants.intent) *
    100
  const volumeScore = getSearchVolumeScore(item.volume)
  const kdScore = getKDScore(item.kd)

  if (debug) {
    console.log(scoreConstants)
    console.log(item, kdScore, volumeScore)
    console.log(
      scoreConstants.difficulty * kdScore,
      scoreConstants.volume * volumeScore,
      scoreConstants.gap * (item.gap ? 100 : 0),
      scoreConstants.intent * item.intent_score * 100,
      scoreConstants.similarity * (item.cosine_similarity ?? 0)
    )
  }

  const score =
    total === 0
      ? 0
      : (scoreConstants.difficulty * kdScore +
          scoreConstants.volume * volumeScore +
          scoreConstants.gap * (item.gap ? 100 : 0) +
          scoreConstants.intent * item.intent_score * 100 +
          scoreConstants.similarity * (item.cosine_similarity ?? 0) * 100) /
        total

  return score
}

export { truncate, getInitials, getCalculatedScore }

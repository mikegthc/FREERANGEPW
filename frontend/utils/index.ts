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
  return 1 - kd / 100
}

export { truncate, getInitials, getSearchVolumeScore, getKDScore }

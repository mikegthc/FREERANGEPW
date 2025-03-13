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

export { truncate, getInitials }

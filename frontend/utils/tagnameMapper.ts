export function tagnameMapper(HTMLAttributes: Record<string, any>) {
  switch (HTMLAttributes.type) {
    case 'Heading':
      return 'h' + HTMLAttributes.level
    case 'List':
      return 'ul'
    case 'bulletList':
      return 'ol'
    case 'orderedList':
      return 'ol'
    default:
      return 'p'
  }
}

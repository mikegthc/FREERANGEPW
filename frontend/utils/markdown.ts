// utils/markdown.ts
import MarkdownIt from 'markdown-it'
import TurndownService from 'turndown'

const md = new MarkdownIt({
  html: true,
  breaks: true,
  linkify: true
})

const turndown = new TurndownService({
  headingStyle: 'atx',
  hr: '---',
  bulletListMarker: '-',
  codeBlockStyle: 'fenced'
})

// Add custom Turndown rules if needed
turndown.addRule('customParagraph', {
  filter: 'p',
  replacement: (content) => `${content}\n\n`
})

export const toHTML = (markdown: string): string => {
  return md.render(markdown)
}

export const toMarkdown = (html: string): string => {
  return turndown.turndown(html)
}

export const getTextContent = (html: string): string => {
  const div = document.createElement('div')
  div.innerHTML = html
  return div.textContent || div.innerText || ''
}

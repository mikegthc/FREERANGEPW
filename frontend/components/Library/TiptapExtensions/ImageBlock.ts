import { Image as TiptapImage } from '@tiptap/extension-image'
import { VueNodeViewRenderer } from '@tiptap/vue-3'
// @ts-ignore - Vue SFC import for NodeView
import ImageBlockView from './ImageBlockView.vue'

export const ImageBlock = TiptapImage.extend({
  name: 'imageBlock',

  addAttributes() {
    // Include default image attributes and add an optional display name
    const parent = (TiptapImage.config as any)?.addAttributes?.() || {}
    return {
      ...parent,
      name: {
        default: null
      }
    }
  },

  addNodeView() {
    return VueNodeViewRenderer(ImageBlockView)
  },

  parseHTML() {
    // TODO: Remove this once we have a proper figure structure in the editor
    return []
    // Support parsing both custom <figure> structure and plain <img>
    return [
      {
        tag: 'figure[data-type="imageBlock"]',
        getAttrs: (element: any) => {
          const el = element as HTMLElement
          const img = el.querySelector('img')
          const caption = el.querySelector('figcaption')
          if (!img) return false
          return {
            src: img.getAttribute('src'),
            alt: img.getAttribute('alt') || '',
            title: img.getAttribute('title') || '',
            name: caption?.textContent || null
          }
        }
      },
      { tag: 'img' }
    ]
  },

  renderHTML({ HTMLAttributes }: { HTMLAttributes: any }) {
    // Render as a figure for exported HTML while keeping attrs on img
    const { name, ...imgAttrs } = HTMLAttributes as Record<string, any>
    const figureAttrs: Record<string, any> = { 'data-type': 'imageBlock' }
    const children: any[] = [['img', imgAttrs]]
    if (name) {
      children.push(['figcaption', {}, String(name)])
    }
    return ['figure', figureAttrs, ...children]
  }
})

export default ImageBlock

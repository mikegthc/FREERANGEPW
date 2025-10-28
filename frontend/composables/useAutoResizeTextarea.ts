import { nextTick, type Ref } from 'vue'

export function useAutoResizeTextarea(
  textareaRefs: Ref<HTMLTextAreaElement | undefined>[]
) {
  // Auto-resize function for textareas
  const autoResizeTextarea = (event: Event | HTMLTextAreaElement) => {
    let textarea: HTMLTextAreaElement | null = null

    if (event instanceof Event) {
      // For events, try to get the textarea element
      const target = event.target as HTMLElement
      if (target && target.tagName === 'TEXTAREA') {
        textarea = target as HTMLTextAreaElement
      } else if (target && target.tagName !== 'TEXTAREA') {
        // If target is not textarea, try to find a textarea within it
        textarea = target.querySelector('textarea') as HTMLTextAreaElement
      }
    } else {
      textarea = event
    }

    if (textarea && textarea.style && textarea instanceof HTMLTextAreaElement) {
      // Reset height to auto to get the correct scrollHeight
      textarea.style.height = 'auto'
      // Set height to scrollHeight to fit content
      textarea.style.height = `${textarea.scrollHeight}px`
    }
  }

  // Function to resize all textareas
  const resizeAllTextareas = () => {
    nextTick(() => {
      textareaRefs.forEach((textareaRef) => {
        if (textareaRef.value) {
          autoResizeTextarea(textareaRef.value)
        }
      })
    })
  }

  // Function to resize a specific textarea by index
  const resizeTextarea = (index: number) => {
    nextTick(() => {
      const textareaRef = textareaRefs[index]
      if (textareaRef?.value) {
        autoResizeTextarea(textareaRef.value)
      }
    })
  }

  return {
    autoResizeTextarea,
    resizeAllTextareas,
    resizeTextarea
  }
}

// Alternative composable for single textarea
export function useAutoResizeSingleTextarea(
  textareaRef: Ref<HTMLTextAreaElement | undefined>
) {
  // Auto-resize function for single textarea
  const autoResizeTextarea = (event: Event | HTMLTextAreaElement) => {
    let textarea: HTMLTextAreaElement | null = null

    if (event instanceof Event) {
      // For events, try to get the textarea element
      const target = event.target as HTMLElement
      if (target && target.tagName === 'TEXTAREA') {
        textarea = target as HTMLTextAreaElement
      } else if (target && target.tagName !== 'TEXTAREA') {
        // If target is not textarea, try to find a textarea within it
        textarea = target.querySelector('textarea') as HTMLTextAreaElement
      }
    } else {
      textarea = event
    }

    if (textarea && textarea.style && textarea instanceof HTMLTextAreaElement) {
      // Reset height to auto to get the correct scrollHeight
      textarea.style.height = 'auto'
      // Set height to scrollHeight to fit content
      textarea.style.height = `${textarea.scrollHeight}px`
    }
  }

  // Function to resize the textarea
  const resizeTextarea = () => {
    nextTick(() => {
      if (textareaRef.value) {
        autoResizeTextarea(textareaRef.value)
      }
    })
  }

  return {
    autoResizeTextarea,
    resizeTextarea
  }
}

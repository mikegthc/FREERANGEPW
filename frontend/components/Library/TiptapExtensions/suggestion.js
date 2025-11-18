import { computePosition, shift, offset } from '@floating-ui/dom'
import { posToDOMRect, VueRenderer } from '@tiptap/vue-3'
import CommandsMenu from './CommandsMenu.vue'



const updatePosition = (editor, element) => {
    const virtualElement = {
        getBoundingClientRect: () => posToDOMRect(editor.view, editor.state.selection.from, editor.state.selection.to),
    }

    computePosition(virtualElement, element, {
        placement: 'bottom-start',
        strategy: 'absolute',
        middleware: [
            offset(4), // Small offset to space it from the slash
            shift({ padding: 8 }) // Keep it within viewport bounds horizontally
        ],
    }).then(({ x, y, strategy }) => {
        element.style.width = 'max-content'
        element.style.position = strategy
        element.style.left = `${x}px`
        element.style.top = `${y}px`
    })
}

export default function createSuggestion(callbacks = {}) {
    const { onItemSelected, onItemData } = callbacks

    return {
        items: ({ query }) => {
            return [
                {
                    title: 'Heading 1',
                    command: ({ editor, range }) => {
                        editor.chain().focus().deleteRange(range).setNode('heading', { level: 1 }).run()
                    },
                },
                {
                    title: 'Heading 2',
                    command: ({ editor, range }) => {
                        editor.chain().focus().deleteRange(range).setNode('heading', { level: 2 }).run()
                    },
                },
                {
                    title: 'Bold',
                    command: ({ editor, range }) => {
                        editor.chain().focus().deleteRange(range).setMark('bold').run()
                    },
                },
                {
                    title: 'Italic',
                    command: ({ editor, range }) => {
                        editor.chain().focus().deleteRange(range).setMark('italic').run()
                    },
                },
            ]
                .filter(item => item.title.toLowerCase().startsWith(query.toLowerCase()))
                .slice(0, 10)
        },

        render: () => {
            let component
            let scrollHandler = null
            let resizeHandler = null
            let editorInstance = null
            let editorScrollElement = null

            const handleScroll = () => {
                if (component && component.element && editorInstance) {
                    updatePosition(editorInstance, component.element)
                }
            }

            const handleResize = () => {
                if (component && component.element && editorInstance) {
                    updatePosition(editorInstance, component.element)
                }
            }

            return {
                onStart: props => {
                    component = new VueRenderer(CommandsMenu, {
                        props: {
                            ...props,
                            editor: props.editor,
                        },
                        editor: props.editor,
                    })

                    if (!props.clientRect) {
                        return
                    }

                    editorInstance = props.editor
                    component.element.style.position = 'absolute'

                    document.body.appendChild(component.element)

                    updatePosition(props.editor, component.element)

                    // Add scroll and resize listeners
                    scrollHandler = handleScroll
                    resizeHandler = handleResize

                    // Listen to scroll on window and all scrollable containers
                    window.addEventListener('scroll', scrollHandler, true)
                    window.addEventListener('resize', resizeHandler)

                    // Also listen to scroll on the editor container and its parents
                    editorScrollElement = props.editor.view.dom.closest('.overflow-auto') ||
                        props.editor.view.dom.closest('[class*="overflow"]') ||
                        props.editor.view.dom.parentElement

                    if (editorScrollElement) {
                        editorScrollElement.addEventListener('scroll', scrollHandler, true)
                    }
                },

                onUpdate(props) {
                    component.updateProps(props)

                    if (!props.clientRect) {
                        return
                    }

                    updatePosition(props.editor, component.element)
                },

                onKeyDown(props) {
                    if (props.event.key === 'Escape') {
                        // Clean up listeners
                        if (scrollHandler) {
                            window.removeEventListener('scroll', scrollHandler, true)
                            window.removeEventListener('resize', resizeHandler)

                            if (editorScrollElement) {
                                editorScrollElement.removeEventListener('scroll', scrollHandler, true)
                            }
                        }

                        if (component) {
                            component.destroy()
                            if (component.element) {
                                component.element.remove()
                            }
                        }

                        // Reset references
                        scrollHandler = null
                        resizeHandler = null
                        editorInstance = null
                        editorScrollElement = null

                        return true
                    }

                    return component.ref?.onKeyDown(props)
                },

                onExit() {
                    // Clean up listeners
                    if (scrollHandler) {
                        window.removeEventListener('scroll', scrollHandler, true)
                        window.removeEventListener('resize', resizeHandler)

                        if (editorScrollElement) {
                            editorScrollElement.removeEventListener('scroll', scrollHandler, true)
                        }
                    }

                    if (component) {
                        component.destroy()
                        if (component.element) {
                            component.element.remove()
                        }
                    }

                    // Reset references
                    scrollHandler = null
                    resizeHandler = null
                    editorInstance = null
                    editorScrollElement = null
                },
            }
        }
    }
}
import { computePosition, shift, offset, size } from '@floating-ui/dom'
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
            // Removed flip middleware to force menu to always open at bottom
            shift({ padding: 8 }), // Keep it within viewport bounds horizontally
            size({
                apply({ availableHeight, elements }) {
                    // When there's limited vertical space (near bottom or top of viewport),
                    // constrain the menu height to available space and enable scrolling
                    // This allows the menu to grow upward when positioned at the bottom
                    if (availableHeight < 400) {
                        elements.floating.style.maxHeight = `${Math.max(availableHeight, 200)}px`
                        elements.floating.style.overflowY = 'auto'
                    } else {
                        // Plenty of space, no constraint needed
                        elements.floating.style.maxHeight = ''
                        elements.floating.style.overflowY = ''
                    }
                },
                padding: 8
            })
        ],
    }).then(({ x, y, strategy, placement }) => {
        element.style.width = 'max-content'
        element.style.position = strategy
        element.style.left = `${x}px`
        element.style.top = `${y}px`

        // Always set to bottom since we're forcing bottom placement
        element.setAttribute('data-placement', 'bottom')
    })
}

export default function createSuggestion(callbacks = {}) {
    const { onItemSelected, onItemData } = callbacks

    return {
        items: ({ query }) => {
            const q = (query || '').trim().toLowerCase()

            const tableHtml = [
                '<table><tbody>',
                '<tr><td><p></p></td><td><p></p></td><td><p></p></td></tr>',
                '<tr><td><p></p></td><td><p></p></td><td><p></p></td></tr>',
                '<tr><td><p></p></td><td><p></p></td><td><p></p></td></tr>',
                '</tbody></table>'
            ].join('')

            const allItems = [
                // AI
                {
                    id: 'ask-ai',
                    category: 'ai',
                    title: 'Ask AI',
                    // handled by CommandsMenu (does not close the menu)
                    command: () => { },
                },
                {
                    id: 'continue-writing',
                    category: 'ai',
                    title: 'Continue writing',
                    // handled by CommandsMenu (does not close the menu)
                    command: () => { },
                },

                // Basic blocks
                {
                    id: 'heading-1',
                    category: 'block',
                    title: 'Heading 1',
                    command: ({ editor, range }) => {
                        editor.chain().focus().deleteRange(range).toggleHeading({ level: 1 }).run()
                    },
                },
                {
                    id: 'heading-2',
                    category: 'block',
                    title: 'Heading 2',
                    command: ({ editor, range }) => {
                        editor.chain().focus().deleteRange(range).toggleHeading({ level: 2 }).run()
                    },
                },
                {
                    id: 'heading-3',
                    category: 'block',
                    title: 'Heading 3',
                    command: ({ editor, range }) => {
                        editor.chain().focus().deleteRange(range).toggleHeading({ level: 3 }).run()
                    },
                },
                {
                    id: 'bullet-list',
                    category: 'block',
                    title: 'Bullet List',
                    command: ({ editor, range }) => {
                        editor.chain().focus().deleteRange(range).toggleBulletList().run()
                    },
                },
                {
                    id: 'ordered-list',
                    category: 'block',
                    title: 'Numbered List',
                    command: ({ editor, range }) => {
                        editor.chain().focus().deleteRange(range).toggleOrderedList().run()
                    },
                },
                {
                    id: 'table',
                    category: 'block',
                    title: 'Table',
                    command: ({ editor, range }) => {
                        editor.chain().focus().deleteRange(range).insertContent(tableHtml).run()
                    },
                },
            ]

            return allItems
                .filter(item => q === '' || item.title.toLowerCase().includes(q))
                .slice(0, 15)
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
                    const forwardedProps = {
                        editor: props.editor,
                        items: props.items,
                        query: props.query,
                        command: props.command,
                    }

                    component = new VueRenderer(CommandsMenu, {
                        props: forwardedProps,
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
                    if (!component) return

                    const forwardedProps = {
                        editor: props.editor,
                        items: props.items,
                        query: props.query,
                        command: props.command,
                    }

                    component.updateProps(forwardedProps)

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
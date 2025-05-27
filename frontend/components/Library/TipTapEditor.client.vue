<template>
  <div>
    <BubbleMenu
      :editor="editor"
      :tippy-options="{ duration: 100 }"
      v-if="editor">
      <div class="bubble-menu relative">
        <div v-if="bm">
          <Menubar>
            <MenubarMenu>
              <MenubarTrigger class="color-text-magic">Ask AI</MenubarTrigger>
              <MenubarContent>
                <MenubarItem>Improve Writing</MenubarItem>
                <MenubarItem>Make longer</MenubarItem>
                <MenubarItem>Make Shorter</MenubarItem>
                <MenubarItem>Fix Spelling & Grammar</MenubarItem>
                <MenubarItem>Simplify Language</MenubarItem>
                <MenubarItem>Simplify Language</MenubarItem>
              </MenubarContent>
            </MenubarMenu>
            <Separator orientation="vertical" />
            <MenubarMenu>
              <MenubarTrigger
                @click="editor.chain().focus().toggleBold().run()">
                Bold
              </MenubarTrigger>
            </MenubarMenu>
            <MenubarMenu>
              <MenubarTrigger
                @click="editor.chain().focus().toggleItalic().run()">
                Italic
              </MenubarTrigger>
            </MenubarMenu>
            <MenubarMenu>
              <MenubarTrigger
                @click="editor.chain().focus().toggleStrike().run()">
                Strike
              </MenubarTrigger>
            </MenubarMenu>
            <Separator orientation="vertical" />
            <MenubarMenu>
              <MenubarTrigger>Color</MenubarTrigger>
              <MenubarContent>
                <MenubarItem @click="editor.chain().focus().unsetColor().run()">
                  Default
                </MenubarItem>
                <MenubarItem
                  @click="editor.chain().focus().setColor('#6b7280').run()">
                  Gray
                </MenubarItem>
                <MenubarItem
                  @click="editor.chain().focus().setColor('#92400e').run()">
                  Brown
                </MenubarItem>
                <MenubarItem
                  @click="editor.chain().focus().setColor('#f97316').run()">
                  Orange
                </MenubarItem>
                <MenubarItem
                  @click="editor.chain().focus().setColor('#eab308').run()">
                  Yellow
                </MenubarItem>
                <MenubarItem
                  @click="editor.chain().focus().setColor('#16a34a').run()">
                  Green
                </MenubarItem>
                <MenubarItem
                  @click="editor.chain().focus().setColor('#2563eb').run()">
                  Blue
                </MenubarItem>
                <MenubarItem
                  @click="editor.chain().focus().setColor('#9333ea').run()">
                  Purple
                </MenubarItem>
                <MenubarItem
                  @click="editor.chain().focus().setColor('#ec4899').run()">
                  Pink
                </MenubarItem>
                <MenubarItem
                  @click="editor.chain().focus().setColor('#e11d48').run()">
                  Red
                </MenubarItem>
              </MenubarContent>
            </MenubarMenu>
          </Menubar>
        </div>
        <div
          v-if="!bm"
          class="flex flex-row">
          <input name="test" />
          <button @click="replace">Increment</button>
        </div>
      </div>
    </BubbleMenu>
    <LibraryFloatingMenu
      v-if="hoveredNode"
      :editor="editor"
      :targetNode="hoveredNode"
      @hover-state="manageMenuHoverState"
      @dropdown-action="floatingMenuAction" />
    <EditorContent
      :editor="editor"
      @mouseover="onMouseOver"
      @mouseout="onMouseOut" />
    <div
      ref="hoverAnchor"
      class="hover-anchor"></div>
  </div>
</template>

<script setup lang="ts">
import { Editor, EditorContent, BubbleMenu, posToDOMRect } from '@tiptap/vue-3'
import Heading from '@tiptap/extension-heading'
import { Color } from '@tiptap/extension-color'
import StarterKit from '@tiptap/starter-kit'
import TextStyle from '@tiptap/extension-text-style'

let editor = ref<undefined | Editor>(undefined)

const hoveredNode = ref(null)
const isHoveringMenu = ref(false)
let hideTimeout = null

const bm = ref(true)

const hoveredInsertPos = computed(() => {
  if (!hoveredNode.value || !editor.value) return null

  const { view, state } = editor.value
  const dom = hoveredNode.value
  const pos = view.posAtDOM(dom, 0)

  const resolved = state.doc.resolve(pos)
  const node = state.doc.nodeAt(resolved.pos)
  if (!node) return null

  // Get position *after* the hovered node (correct depth)

  const insertPos = resolved.after(resolved.depth)

  return insertPos
})

const content = defineModel<string>()

onMounted(() => {
  editor.value = new Editor({
    content: content.value,
    extensions: [
      Heading,
      Color,
      TextStyle,
      StarterKit.configure({
        heading: {
          levels: [1, 2, 3, 4, 5, 6]
        }
      })
    ]
  })
  window.tiptap = editor.value
})

function onMouseOver(event) {
  const target = event.target
  if (['P', 'H1', 'H2', 'H3', 'H4', 'H5', 'H6'].includes(target.nodeName)) {
    clearTimeout(hideTimeout)
    hoveredNode.value = target
  }
}

function onMouseOut() {
  hideTimeout = setTimeout(() => {
    if (!isHoveringMenu.value) {
      hoveredNode.value = null
    }
  }, 150) // small delay so user can move to floating menu
}

onBeforeUnmount(() => {
  if (editor.value != undefined) {
    editor.value.destroy()
  }
})

const replace = () => {
  // Replace selected
  editor.value
    ?.chain()
    .focus()
    .insertContentAt(
      {
        from: editor.value.state.selection.from,
        to: editor.value.state.selection.to
      },
      'REPLACED'
    )
    .run()

  // Replace node
  // editor.value.commands.command(({ tr, state, dispatch }) => {
  //   const { selection } = state
  //   const { from, to } = selection

  //   // Get node at the current selection
  //   const node = state.doc.nodeAt(from)

  //   if (!node) return false

  //   // Calculate text range inside the node
  //   const nodeSize = node.nodeSize
  //   const startPos = from
  //   const endPos = from + nodeSize - 2 // exclude opening and closing tokens

  //   // Replace text
  //   tr.insertText('New text goes here', startPos, endPos)

  //   if (dispatch) dispatch(tr)
  //   return true
  // })

  //append next text node
  // editor.value.commands.command(({ tr, state, dispatch }) => {
  //   const { selection, schema } = state
  //   const { from } = selection

  //   const selectedNode = state.doc.nodeAt(from)
  //   if (!selectedNode) return false

  //   const nodeEndPos = from + selectedNode.nodeSize

  //   // Create a new paragraph node (or any other type)
  //   const newNode = schema.nodes.paragraph.create(
  //     {},
  //     schema.text('This is a new node')
  //   )

  /** Heading
     * const newNode = schema.nodes.heading.create({ level: 2 }, schema.text('New Heading'));
        tr.insert(nodeEndPos, newHeading);

     */

  // Insert the new node after the selected node
  // tr.insert(nodeEndPos, newNode)

  // if (dispatch) dispatch(tr)
  // return true
  // })
}

const manageMenuHoverState = (val) => {
  isHoveringMenu.value = val
  if (!val) {
    hideTimeout = setTimeout(() => {
      hoveredNode.value = null
    }, 150)
  }
}

const floatingMenuAction = (action) => {
  switch (action) {
    case 'h1':
    case 'h2':
    case 'h3':
    case 'h4':
    case 'h5':
    case 'h6':
      const headingLevel = parseInt(action.substring(1))
      editor.value.commands.toggleHeading({
        level: headingLevel
      })

      break
    case 'p':
      editor.value.commands.toggleNode('paragraph', 'paragraph')
      break

    case 'ul':
      editor.value.commands.toggleBulletList(true)
      break
    case 'ol':
      editor.value.commands.toggleOrderedList(true)
      break

    default:
      break
  }
}
</script>

<style lang="scss">
/* Basic editor styles */
.tiptap {
  outline: none;

  :first-child {
    margin-top: 0;
  }

  /*For hover menu*/
  ul,
  ol,
  h1,
  h2,
  h3,
  h4,
  h5,
  h6,
  p {
    padding-left: 2rem;
    margin: 1.25rem;
  }

  /* List styles */
  ul,
  ol {
    padding: 0 1rem;
    margin: 1.25rem 1rem 1.25rem 0.4rem;

    li p {
      margin-top: 0.25em;
      margin-bottom: 0.25em;
    }
  }

  ul {
    list-style: disc;
  }

  /* Heading styles */
  h1,
  h2,
  h3,
  h4,
  h5,
  h6 {
    line-height: 1.1;
    margin-top: 2.5rem;
    text-wrap: pretty;
  }

  h1,
  h2,
  h3 {
    font-weight: 600;
  }

  h1 {
    font-size: 2.5em;
  }

  h2 {
    font-size: 1.5rem;
  }

  h3 {
    font-size: 1.25rem;
  }

  h4,
  h5,
  h6 {
    font-size: 1rem;
    font-weight: 600;
  }

  /* Code and preformatted text styles */
  code {
    background-color: var(--purple-light);
    border-radius: 0.4rem;
    color: var(--black);
    font-size: 0.85rem;
    padding: 0.25em 0.3em;
  }

  pre {
    background: var(--black);
    border-radius: 0.5rem;
    color: var(--white);
    font-family: 'JetBrainsMono', monospace;
    margin: 1.5rem 0;
    padding: 0.75rem 1rem;

    code {
      background: none;
      color: inherit;
      font-size: 0.8rem;
      padding: 0;
    }
  }

  blockquote {
    border-left: 3px solid var(--gray-3);
    margin: 1.5rem 0;
    padding-left: 1rem;
  }

  hr {
    border: none;
    border-top: 1px solid var(--gray-2);
    margin: 2rem 0;
  }
}

/* Bubble menu */
.bubble-menu {
  background-color: var(--white);
  border: 1px solid var(--gray-1);
  border-radius: 0.7rem;
  box-shadow: var(--shadow);
  display: flex;
  gap: 0.5rem;
  padding: 0.2rem;

  button {
    background-color: unset;

    &:hover {
      background-color: var(--gray-3);
    }

    &.is-active {
      background-color: var(--purple);

      &:hover {
        background-color: var(--purple-contrast);
      }
    }
  }
}
</style>

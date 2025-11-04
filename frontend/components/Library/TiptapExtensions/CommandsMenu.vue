<template>
  <div>
    <template v-if="step === 'initial'">
      <div class="relative rounded-sm border color-bg shadow-md">
        <div class="w-60 flex flex-col p-1 items-start">
          <div class="text-zinc-500 text-xs p-2 hidden self-stretch">
            Use AI to do more
          </div>
          <nav class="flex flex-col text-sm self-stretch">
            <div class="text-zinc-500 text-xs p-2">Use AI to do more</div>
            <button
              class="flex p-1.5 items-center gap-2 self-stretch hover:color-bg-elevated"
              type="button"
              @click="selectItem('ask-ai')">
              <LucideSparkles
                :size="16"
                class="color-icon-magic" />
              Ask AI
            </button>
            <button
              class="flex p-1.5 items-center gap-2 self-stretch hover:color-bg-elevated"
              type="button"
              @click="generate({ operation: 'continue writing' })">
              <LucidePlay
                :size="16"
                class="color-icon-interactive" />
              Continue writing
            </button>
          </nav>
          <div class="text-zinc-500 text-xs p-2">Basic blocks</div>
          <nav class="flex flex-col text-sm self-stretch">
            <button
              class="flex p-1.5 items-center gap-2 self-stretch hover:color-bg-elevated"
              type="button"
              @click="toggleBlock('heading', 1)">
              <LucideHeading1
                :size="16"
                class="color-icon-muted" />
              Heading 1
            </button>
            <button
              class="flex p-1.5 items-center gap-2 self-stretch hover:color-bg-elevatedevated"
              type="button"
              @click="toggleBlock('heading', 2)">
              <LucideHeading2
                :size="16"
                class="color-icon-muted" />
              Heading 2
            </button>
            <button
              class="flex p-1.5 items-center gap-2 self-stretch hover:color-bg-elevated"
              type="button"
              @click="toggleBlock('heading', 3)">
              <LucideHeading3
                :size="16"
                class="color-icon-muted" />
              Heading 3
            </button>
            <button
              class="flex p-1.5 items-center gap-2 self-stretch hover:color-bg-elevated"
              type="button"
              @click="toggleBlock('bullet-list')">
              <LucideList
                :size="16"
                class="color-icon-muted" />
              Bullet List
            </button>
            <button
              class="flex p-1.5 items-center gap-2 self-stretch hover:color-bg-elevated"
              type="button"
              @click="toggleBlock('ordered-list')">
              <LucideListOrdered
                :size="16"
                class="color-icon-muted" />
              Numbered List
            </button>
          </nav>
        </div>
      </div>
    </template>
    <template v-else-if="step === 'ai-suggestions'">
      <LibraryTiptapExtensionsAICommandsMenu
        :editor="editor"
        @generate="generate" />
    </template>
    <template v-else-if="step === 'ai-result'">
      <LibraryTiptapExtensionsAIResultMenu
        type="generate"
        :result="generatedResult"
        @accept="acceptText"
        @tryagain="generate(generatePayload)"
        @discard="discard"
        @customPrompt="generate({ operation: 'custom', prompt: $event })" />
    </template>
  </div>
</template>

<script lang="ts" setup>
import {
  LucideHeading1,
  LucideHeading2,
  LucideHeading3,
  LucideList,
  LucideListOrdered,
  LucidePencil,
  LucidePlay,
  LucideSparkles
} from 'lucide-vue-next'
import { DocumentService } from '~/services/documentService'
import { useContentStore } from '~/store/content'
import { useBlockMapperStore } from '~/store/blockMapper'

const contentStore = useContentStore()
const blockMapper = useBlockMapperStore()

const props = defineProps({
  editor: {
    type: Object,
    required: true
  }
})

const { editor } = props

const step = ref('initial')

const toggleBlock = (type, level = null) => {
  if (!deleteSlash()) return
  // Get the current suggestion range to delete the "/" trigger

  const chain = editor.chain().focus()
  switch (type) {
    case 'heading':
      chain.toggleHeading({ level }).run()
      break
    case 'ordered-list':
      chain.toggleOrderedList().run()
      break
    case 'bullet-list':
      chain.toggleBulletList().run()
      break
    default:
      chain.run()
  }
}

const selectItem = (action) => {
  // Delete the "/" trigger first
  const { from, to } = editor.state.selection
  const rangeStart = Math.max(0, from - 1)
  const rangeEnd = to

  //editor.chain().focus().deleteRange({ from: rangeStart, to: rangeEnd }).run()

  // Handle AI actions
  if (action === 'ask-ai') {
    step.value = 'ai-suggestions'
  } else if (action === 'continue-writing') {
    step.value = 'ai-result'
  }
}

const getSelectionCustomBlockID = () => {
  const { $from, $to } = editor.state.selection

  const topLevelNode = $from.node(1)

  const id = topLevelNode?.attrs?.id

  if (typeof id === 'string' && id.startsWith('temp-')) {
    const resolved = blockMapper.resolveId(id)
    return resolved
  }

  return id
}

const generatedText = ref('')
const generatePayload = ref(null)
const responseID = ref<string | null>(null)
const generatedResult = ref('')
const newCurrent = ref<string | null>(null)

const generate = async (operation: any) => {
  console.log('generate operation:', operation)
  const blockID = getSelectionCustomBlockID()
  const documentID = contentStore.document?.id
  if (!documentID || !blockID) return

  generatePayload.value = {
    ...operation,
    response_id: responseID.value,
    current_content: '',
    selection: ''
  }

  generatedResult.value = ''
  step.value = 'ai-result'

  DocumentService.generateContentDocumentContent(
    documentID,
    blockID,
    generatePayload.value,
    {
      onDelta: (chunk) => {
        generatedResult.value += chunk
      },
      onResponseID: (text: string) => (responseID.value = text),
      onFinal: (result) => {
        newCurrent.value = result.new_current
      },
      onDone: () => console.log('✅ stream finished')
    }
  )

  /*
  const selection = getSelectedText()
  const blockID = getSelectionCustomBlockID()
  const documentID = contentStore.document?.id

  if (!documentID || !blockID) return

  rewritePayload.value = {
    ...operation,
    response_id: responseID.value,
    selection: newSelection.value ?? selection,
    current_content: newCurrent.value
  }

  replacementResult.value = ''
  activeMenu.value = 3

  DocumentService.rewriteContentDocumentContent(
    documentID,
    blockID,
    rewritePayload.value,
    {
      onDelta: (chunk) => {
        console.log('delta:', chunk)
        replacementResult.value += chunk
      },
      onResponseID: (text: string) => (responseID.value = text),
      onFinal: (result) => {
        newCurrent.value = result.new_current
        newSelection.value = result.replacement
      },
      onDone: () => console.log('✅ stream finished')
    }
  )*/
}

const deleteSlash = (): boolean => {
  const { from, to } = editor.state.selection

  const rangeStart = Math.max(0, from - 1)
  const rangeEnd = to

  editor.chain().focus().deleteRange({ from: rangeStart, to: rangeEnd }).run()

  return true
}

const acceptText = (newText: string) => {
  if (!deleteSlash()) return

  const { $from } = editor.state.selection

  // Find nearest customBlock ancestor depth
  let targetDepth = -1
  for (let d = $from.depth; d >= 0; d--) {
    if ($from.node(d).type.name === 'customBlock') {
      targetDepth = d
      break
    }
  }
  if (targetDepth === -1) return

  // Place cursor at the end of the customBlock and insert text
  const endPos = Math.max(0, $from.end(targetDepth) - 1)
  editor
    .chain()
    .focus()
    .setTextSelection({ from: endPos, to: endPos })
    .insertContent(newText)
    .run()

  step.value = 'initial'
}

const discard = () => {
  step.value = 'initial'
}
</script>

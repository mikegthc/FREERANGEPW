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
              @click="selectItem('continue-writing')">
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
      <LibraryTiptapExtensionsAIResultBubbleMenu
        :result="generatedText"
        @accept="acceptText"
        @tryagain="generate(rewritePayload)"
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

const props = defineProps({
  editor: {
    type: Object,
    required: true
  }
})

const { editor } = props

const step = ref('initial')

const toggleBlock = (type, level = null) => {
  // Get the current suggestion range to delete the "/" trigger
  const { from, to } = editor.state.selection

  // Delete the "/" character by extending the range backwards by 1 character
  const rangeStart = Math.max(0, from - 1)
  const rangeEnd = to

  // Delete the "/" trigger and apply the block format
  const chain = editor
    .chain()
    .focus()
    .deleteRange({ from: rangeStart, to: rangeEnd })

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

const generatedText = ref('')
const rewritePayload = ref(null)

const generate = async (operation) => {
  console.log('generate operation:', operation)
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

const acceptText = (newText: string) => {
  console.log('acceptText newText:', newText)
}

const discard = () => {
  step.value = 'initial'
}
</script>

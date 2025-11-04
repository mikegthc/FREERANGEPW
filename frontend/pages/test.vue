<template>
  <div class="p-8 max-w-4xl mx-auto">
    <h1 class="text-2xl font-bold mb-6">Streaming Test Page</h1>

    <div class="space-y-4 mb-6">
      <div>
        <label class="block text-sm font-medium mb-2">Document ID</label>
        <Input
          v-model="documentId"
          placeholder="Enter document ID"
          type="number" />
      </div>

      <div>
        <label class="block text-sm font-medium mb-2">Block ID</label>
        <Input
          v-model="blockId"
          placeholder="Enter block ID"
          type="number" />
      </div>

      <div>
        <label class="block text-sm font-medium mb-2">Operation</label>
        <select
          v-model="operation"
          class="w-full p-2 border rounded">
          <option value="generate faq">Generate FAQ</option>
          <option value="continue writing">Continue Writing</option>

          <option value="custom">Custom</option>
        </select>
      </div>

      <div v-if="operation === 'custom'">
        <label class="block text-sm font-medium mb-2">Custom Prompt</label>
        <Input
          v-model="customPrompt"
          placeholder="Enter custom prompt" />
      </div>

      <Button
        @click="startStreaming"
        :disabled="isStreaming || !documentId || !blockId">
        {{ isStreaming ? 'Streaming...' : 'Start Streaming' }}
      </Button>
    </div>

    <div
      v-if="error"
      class="mb-4 p-4 bg-red-100 border border-red-400 text-red-700 rounded">
      Error: {{ error }}
    </div>

    <div class="grid grid-cols-2 gap-4">
      <!-- Raw Markdown Output -->
      <div>
        <h2 class="text-lg font-semibold mb-2">Raw Markdown</h2>
        <textarea
          v-model="rawMarkdown"
          class="w-full h-64 p-3 border rounded font-mono text-sm"
          readonly
          placeholder="Streamed markdown will appear here..." />
        <div class="mt-2 text-sm text-gray-600">
          Length: {{ rawMarkdown.length }} characters
        </div>
      </div>

      <!-- Parsed Blocks -->
      <div>
        <h2 class="text-lg font-semibold mb-2">
          Parsed Blocks ({{ parsedBlocks.length }})
        </h2>
        <div class="border rounded p-3 h-64 overflow-y-auto space-y-2">
          <div
            v-for="(block, index) in parsedBlocks"
            :key="index"
            class="p-2 bg-gray-50 rounded border">
            <div class="text-xs font-semibold text-blue-600 mb-1">
              Block {{ index + 1 }}: {{ block.type }}
              <span v-if="block.level">(Level {{ block.level }})</span>
              <span v-if="block.listType">({{ block.listType }})</span>
            </div>
            <div class="text-sm text-gray-700 truncate">
              {{ block.contentPreview }}
            </div>
            <div class="text-xs text-gray-500 mt-1">
              {{ block.content.length }} chars
            </div>
          </div>
          <div
            v-if="parsedBlocks.length === 0"
            class="text-gray-400 text-sm">
            No blocks parsed yet
          </div>
        </div>
      </div>
    </div>

    <!-- Test Markdown Input -->
    <div class="mt-6">
      <h2 class="text-lg font-semibold mb-2">Test Markdown Parsing</h2>
      <textarea
        v-model="testMarkdown"
        class="w-full h-32 p-3 border rounded font-mono text-sm"
        placeholder="Paste markdown here to test parsing..." />
      <Button
        @click="testParsing"
        class="mt-2"
        :disabled="!testMarkdown">
        Test Parsing
      </Button>
    </div>

    <!-- Logs -->
    <div class="mt-6">
      <h2 class="text-lg font-semibold mb-2">Logs</h2>
      <div
        class="bg-gray-900 text-green-400 p-4 rounded h-48 overflow-y-auto font-mono text-xs">
        <div
          v-for="(log, index) in logs"
          :key="index"
          class="mb-1">
          {{ log }}
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { DocumentService } from '~/services/documentService'
import { parseMarkdownIntoBlocks } from '~/utils/editor'
import { Button } from '~/components/ui/button'
import { Input } from '~/components/ui/input'

const documentId = ref<string>('')
const blockId = ref<string>('')
const operation = ref('generate faq')
const customPrompt = ref('')
const isStreaming = ref(false)
const error = ref('')
const rawMarkdown = ref('')
const parsedBlocks = ref<
  Array<{
    type: string
    level?: number
    listType?: string
    content: string
    contentPreview: string
  }>
>([])
const testMarkdown = ref(
  '### Allianz Car Insurance FAQ\n\n#### What types of car insurance does Allianz offer?\nAllianz provides a range of car insurance options...'
)
const logs = ref<string[]>([])

const addLog = (message: string) => {
  const timestamp = new Date().toLocaleTimeString()
  logs.value.push(`[${timestamp}] ${message}`)
  // Keep only last 50 logs
  if (logs.value.length > 50) {
    logs.value = logs.value.slice(-50)
  }
}

const startStreaming = async () => {
  if (!documentId.value || !blockId.value) {
    error.value = 'Please enter Document ID and Block ID'
    return
  }

  isStreaming.value = true
  error.value = ''
  rawMarkdown.value = ''
  parsedBlocks.value = []
  addLog('Starting stream...')

  const payload: any = {
    operation: operation.value === 'custom' ? 'custom' : 'generate faq',
    current_content: '',
    response_id: null,
    selection: ''
  }

  if (operation.value === 'custom' && customPrompt.value) {
    payload.prompt = customPrompt.value
  }

  try {
    await DocumentService.generateContentDocumentContent(
      Number(documentId.value),
      Number(blockId.value),
      payload,
      {
        onDelta: (chunk: string) => {
          rawMarkdown.value += chunk
          addLog(`Delta: ${chunk.substring(0, 50)}...`)
        },
        onResponseID: (id: string) => {
          addLog(`Response ID: ${id}`)
        },
        onFinal: (result: any) => {
          rawMarkdown.value = result.replacement
        },
        onDone: async () => {
          addLog('Stream done! Parsing blocks...')
          try {
            const blocks = parseMarkdownIntoBlocks(rawMarkdown.value)
            parsedBlocks.value = blocks.map((block) => ({
              type: block.type,
              level: block.level,
              listType: block.type === 'list' ? 'ul' : undefined,
              content: block.content,
              contentPreview: block.content.substring(0, 100)
            }))
            addLog(`Parsed ${blocks.length} blocks`)
          } catch (err: any) {
            error.value = `Parsing error: ${err.message}`
            addLog(`Parsing error: ${err.message}`)
          }
          isStreaming.value = false
        },
        onError: (err: Error) => {
          error.value = err.message
          addLog(`Error: ${err.message}`)
          isStreaming.value = false
        }
      }
    )
  } catch (err: any) {
    error.value = err.message || 'Streaming failed'
    addLog(`Streaming error: ${err.message}`)
    isStreaming.value = false
  }
}

const testParsing = () => {
  if (!testMarkdown.value) return

  addLog('Testing markdown parsing...')
  try {
    const blocks = parseMarkdownIntoBlocks(testMarkdown.value)
    parsedBlocks.value = blocks.map((block) => ({
      type: block.type,
      level: block.level,
      listType: block.type === 'list' ? 'ul' : undefined,
      content: block.content,
      contentPreview: block.content.substring(0, 100)
    }))
    addLog(`Parsed ${blocks.length} blocks from test markdown`)
  } catch (err: any) {
    error.value = `Parsing error: ${err.message}`
    addLog(`Parsing error: ${err.message}`)
  }
}
</script>

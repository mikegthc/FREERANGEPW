<template>
  <Popover v-model:open="popoverOpen">
    <PopoverTrigger as-child>
      <Button
        variant="outline"
        role="combobox"
        :aria-expanded="popoverOpen"
        class="w-full justify-between items-start"
        :class="{
          'ring-2 ring-ring ring-offset-2 ring-blue-500': popoverOpen
        }">
        {{ selectedBriefLabel || 'Select' }}
        <LucideChevronDown class="ml-2 h-4 w-4 shrink-0 opacity-50" />
      </Button>
    </PopoverTrigger>
    <PopoverContent
      class="w-[--radix-popover-trigger-width] p-0"
      side="bottom"
      align="start"
      :avoid-collisions="false">
      <Command
        v-model="selectedBriefID"
        class="max-h-52">
        <CommandInput
          placeholder="Search SEO Brief with ID, Name, URL..."
          @input="onInput" />
        <CommandEmpty>
          <span v-if="loading">Loading...</span>
          <span v-else>No results found.</span>
        </CommandEmpty>
        <CommandList>
          <CommandGroup>
            <CommandItem
              v-for="brief in briefs"
              :key="brief.id"
              :value="brief.id"
              @select="itemSelected(brief)">
              <span class="color-text-muted mr-2">
                {{ getIDString(brief.id, '#SB') }}
              </span>
              {{ brief.title }}
            </CommandItem>
          </CommandGroup>
        </CommandList>
      </Command>
    </PopoverContent>
  </Popover>
</template>

<script setup lang="ts">
import { debounce } from 'lodash-es'
import { LucideChevronDown, LucideChevronsUpDown } from 'lucide-vue-next'
import { DocumentService } from '~/services/documentService'
import { getIDString } from '~/utils'
import type { Document } from '~/types/document'

const popoverOpen = ref<boolean>(false)
const loading = ref(false)
const briefs = ref<Document[]>([])
const selectedBriefID = ref('')
const modelValue = defineModel()

const selectedBriefLabel = ref<string | null>(null)

// Cache for document requests
const cache = ref<Map<string, { data: Document[]; timestamp: number }>>(
  new Map()
)
const CACHE_DURATION = 5 * 60 * 1000 // 5 minutes in milliseconds

// Cache utility functions
const getCacheKey = (query: string) => query || 'all-documents'

const isCacheValid = (timestamp: number) => {
  return Date.now() - timestamp < CACHE_DURATION
}

const getCachedData = (key: string): Document[] | null => {
  const cached = cache.value.get(key)
  if (cached && isCacheValid(cached.timestamp)) {
    return cached.data
  }
  return null
}

const setCachedData = (key: string, data: Document[]) => {
  cache.value.set(key, {
    data,
    timestamp: Date.now()
  })
}

const clearCache = () => {
  cache.value.clear()
}

const invalidateCache = (key?: string) => {
  if (key) {
    cache.value.delete(key)
  } else {
    cache.value.clear()
  }
}

const fetchDocuments = async (query: string = '') => {
  const cacheKey = getCacheKey(query)
  const cachedData = getCachedData(cacheKey)

  if (cachedData) {
    briefs.value = cachedData
    return
  }

  loading.value = true
  try {
    const params: any = {
      limit: 10,
      skip: 0,
      status: 'completed'
    }

    // Add search parameter only if query is provided
    if (query) {
      params.search = encodeURIComponent(query)
    }

    const res = await DocumentService.fetchDocuments(params)
    briefs.value = res.items
    setCachedData(cacheKey, res.items)
  } catch (err) {
    console.error('Fetch error:', err)
    briefs.value = []
  } finally {
    loading.value = false
  }
}

const fetchBriefs = debounce(async (query: string) => {
  await fetchDocuments(query)
}, 400) // 400ms debounce

const onInput = (e: Event) => {
  const query = (e.target as HTMLInputElement).value
  fetchBriefs(query)
}

const itemSelected = (brief: Document) => {
  popoverOpen.value = false
  selectedBriefLabel.value = `${getIDString(brief.id, '#SB')} ${brief.title}`
  modelValue.value = brief.id
}

onMounted(() => {
  fetchDocuments()
})
</script>

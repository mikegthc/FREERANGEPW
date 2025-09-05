<template>
  <Popover v-model:open="popoverOpen">
    <PopoverTrigger as-child>
      <Button
        variant="outline"
        role="combobox"
        :aria-expanded="popoverOpen"
        class="w-full justify-between items-start">
        {{ selectedBriefLabel || 'Select' }}
        <LucideChevronDown class="ml-2 h-4 w-4 shrink-0 opacity-50" />
      </Button>
    </PopoverTrigger>
    <PopoverContent class="w-[--radix-popover-trigger-width] p-0">
      <Command v-model="selectedBriefID">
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
              {{ getIDString(brief.id, '#SB') }} {{ brief.title }}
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

const popoverOpen = ref<boolean>(false)
const loading = ref(false)
const briefs = ref<Document[]>([])
const selectedBriefID = ref('')
const modelValue = defineModel()

const selectedBriefLabel = ref<string | null>(null)

const fetchFrameworks = debounce(async (query: string) => {
  if (!query) {
    briefs.value = []
    return
  }

  loading.value = true
  try {
    // Example: call your API with query param
    const res = await $fetch('/api/documents', {
      method: 'GET',
      query: {
        search: encodeURIComponent(query),
        limit: 50,
        skip: 0
      },
      headers: { 'Content-Type': 'application/json' }
    })

    // Expecting API returns [{ value, label }, ...]
    briefs.value = res.items
  } catch (err) {
    console.error('Fetch error:', err)
    briefs.value = []
  } finally {
    loading.value = false
  }
}, 400) // 400ms debounce

const onInput = (e: Event) => {
  const query = (e.target as HTMLInputElement).value
  fetchFrameworks(query)
}

const itemSelected = (brief) => {
  popoverOpen.value = false
  selectedBriefLabel.value = `${getIDString(brief.id, '#SB')} ${brief.title}`
  modelValue.value = brief.id
}
</script>

<template>
  <div class="space-y-4 w-full">
    <div class="px-4 py-4 bg-background sticky top-0 z-10">
      <div class="flex items-center gap-3 w-full">
        <div class="relative min-w-[280px] flex-1">
          <LucideSearch
            class="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
          <Input
            placeholder="Search documents..."
            v-model="searchQuery"
            class="pl-9 h-9" />
        </div>

        <div class="w-[140px]">
          <Select v-model:model-value="selectedPageType">
            <SelectTrigger class="h-9">
              <SelectValue placeholder="Type" />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value="all">Any type</SelectItem>
                <SelectItem
                  v-for="(pageType, pageTypeKey) in pageTypeOptions"
                  :key="pageTypeKey"
                  :value="pageTypeKey">
                  {{ pageType }}
                </SelectItem>
              </SelectGroup>
            </SelectContent>
          </Select>
        </div>

        <div class="w-[140px]">
          <Select v-model:model-value="selectedStatus">
            <SelectTrigger class="h-9">
              <SelectValue placeholder="Status" />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value="all">Any status</SelectItem>
                <SelectItem
                  v-for="(status, statusKey) in statusOptions"
                  :key="statusKey"
                  :value="statusKey">
                  {{ status }}
                </SelectItem>
              </SelectGroup>
            </SelectContent>
          </Select>
        </div>
      </div>
    </div>

    <div class="p-4 overflow-y-auto">
      <table class="w-full text-sm">
        <tbody>
          <tr v-if="isLoading">
            <td
              colspan="3"
              class="px-4 py-3 text-center text-muted-foreground">
              Loading...
            </td>
          </tr>
          <tr
            v-else-if="!documents.length"
            class="text-muted-foreground">
            <td
              colspan="3"
              class="px-4 py-3 text-center">
              No documents found.
            </td>
          </tr>
          <tr
            v-else
            v-for="document in documents"
            :key="document.id"
            class="border-t first:border-t-0 hover:bg-muted transition-colors cursor-pointer"
            @click="navigateToDocument(document)">
            <td class="w-8">
              <div class="p-2">
                <LucideFilePen
                  class="w-6 h-6 text-amber-700"
                  v-if="document.type === 'content_optimization'" />
                <LucideFileChartColumn
                  class="w-6 h-6 text-blue-600"
                  v-else-if="document.type === 'brief'" />
              </div>
            </td>
            <td class="px-4 py-2 truncate max-w-[420px]">
              <div class="flex flex-col">
                <div class="text-xs text-muted-foreground">
                  {{ getRelatedIDString(document.id, document.type) }}
                </div>
                <div class="text-sm font-medium text-foreground truncate">
                  {{ document.title }}
                </div>
                <div class="text-xs text-muted-foreground">
                  {{ getTypeString(document.type) }}
                </div>
              </div>
            </td>
            <td class="px-4 py-2">
              <div class="flex flex-col items-end gap-1.5 shrink-0">
                <div
                  class="flex items-center gap-1 capitalize"
                  :class="{
                    'text-yellow-700': document.status === 'draft',
                    'text-emerald-700': document.status === 'completed'
                  }">
                  <LucideCircleDotDashed
                    v-if="document.status === 'draft'"
                    class="w-4 h-4" />
                  <LucideCheckCircle2
                    v-else-if="document.status === 'completed'"
                    class="w-4 h-4" />
                  <span class="text-xs font-normal">{{ document.status }}</span>
                </div>
                <span class="text-xs text-muted-foreground">
                  {{ formatRelativeTime(document.created_at) }}
                </span>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="flex items-center justify-end space-x-2 border-t p-4">
      <div
        class="flex items-center justify-end space-x-2 text-sm text-muted-foreground">
        Page {{ pagination.pageIndex + 1 }} of
        {{ Math.ceil(total / pagination.pageSize) }}
      </div>

      <div class="flex items-center justify-end space-x-2">
        <div class="flex items-center gap-1 text-sm">
          <Button
            variant="outline"
            size="sm"
            aria-label="First page"
            class="h-7 w-7 p-0"
            :disabled="pagination.pageIndex === 0"
            @click="goToFirstPage">
            <LucideChevronFirst class="w-4 h-4 text-muted-foreground" />
          </Button>
          <Button
            variant="outline"
            size="sm"
            aria-label="Previous page"
            class="h-7 w-7 p-0"
            :disabled="pagination.pageIndex === 0"
            @click="goToPreviousPage">
            <LucideChevronLeft class="w-4 h-4 text-muted-foreground" />
          </Button>
          <Button
            variant="outline"
            size="sm"
            aria-label="Next page"
            class="h-7 w-7 p-0"
            :disabled="
              pagination.pageIndex >= Math.ceil(total / pagination.pageSize) - 1
            "
            @click="goToNextPage">
            <LucideChevronRight class="w-4 h-4 text-muted-foreground" />
          </Button>
          <Button
            variant="outline"
            size="sm"
            aria-label="Last page"
            class="h-7 w-7 p-0"
            :disabled="
              pagination.pageIndex >= Math.ceil(total / pagination.pageSize) - 1
            "
            @click="goToLastPage">
            <LucideChevronLast class="w-4 h-4 text-muted-foreground" />
          </Button>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  LucideFileChartColumn,
  LucideFilePen,
  LucideFileText,
  LucideSearch,
  LucideCircleDotDashed,
  LucideCheckCircle2,
  LucideChevronFirst,
  LucideChevronLeft,
  LucideChevronRight,
  LucideChevronLast
} from 'lucide-vue-next'
import { MasterDocumentService } from '~/services/masterDocumentService'
import type { Document } from '~/types/document'
import type { MasterDocument } from '~/types/master_document'
import { getIDString, formatRelativeTime } from '~/utils'
import Button from '~/components/ui/button/Button.vue'

const props = defineProps<{
  projectId: number
}>()

const documents = ref<MasterDocument[]>([])
const isLoading = ref(false)
const searchQuery = ref('')
const selectedPageType = ref('all')
const selectedStatus = ref('all')
const total = ref(0)
const pagination = ref({
  pageIndex: 0,
  pageSize: 15
})

const pageTypeOptions = {
  content_optimization: 'Content Optimizations',
  brief: 'SEO Briefs'
}

const statusOptions = {
  draft: 'Draft',
  completed: 'Completed'
}

const fetchDocuments = async () => {
  try {
    isLoading.value = true
    const filters: Record<string, any> = { project_id: props.projectId }
    if (searchQuery.value.trim()) {
      filters.search = searchQuery.value.trim()
    }
    if (selectedPageType.value !== 'all') {
      filters.d_type = selectedPageType.value
    }
    if (selectedStatus.value !== 'all') {
      filters.status = selectedStatus.value
    }

    // Add pagination parameters
    filters.skip = pagination.value.pageIndex * pagination.value.pageSize
    filters.limit = pagination.value.pageSize

    const response = await MasterDocumentService.fetchMasterDocuments(filters)
    documents.value = response.items
    total.value = response.total
  } catch (error) {
    console.error(error)
    documents.value = []
    total.value = 0
  } finally {
    isLoading.value = false
  }
}

onMounted(fetchDocuments)

watch([searchQuery, selectedPageType, selectedStatus], () => {
  pagination.value.pageIndex = 0
  fetchDocuments()
})

watch(
  () => pagination.value.pageIndex,
  () => {
    fetchDocuments()
  }
)

const getRelatedIDString = (id: number, type: MasterDocument['type']) => {
  const prefix = type === 'brief' ? '#SB' : '#CO'
  return getIDString(String(id), prefix)
}

const getTypeString = (type: MasterDocument['type']) => {
  if (type === 'content_optimization') {
    return 'Content Optimization'
  }
  if (type === 'brief') {
    return 'SEO Brief'
  }
  return '-'
}

const navigateToDocument = (document: MasterDocument) => {
  if (document.type === 'content_optimization') {
    navigateTo(`/content/${document.id}`)
  }
  if (document.type === 'brief') {
    navigateTo(`/documents/${document.id}`)
  }
}

const goToFirstPage = () => {
  pagination.value.pageIndex = 0
}

const goToPreviousPage = () => {
  if (pagination.value.pageIndex > 0) {
    pagination.value.pageIndex--
  }
}

const goToNextPage = () => {
  const maxPage = Math.ceil(total.value / pagination.value.pageSize) - 1
  if (pagination.value.pageIndex < maxPage) {
    pagination.value.pageIndex++
  }
}

const goToLastPage = () => {
  const maxPage = Math.ceil(total.value / pagination.value.pageSize) - 1
  pagination.value.pageIndex = maxPage
}
</script>

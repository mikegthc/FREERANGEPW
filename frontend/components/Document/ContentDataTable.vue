<template>
  <div v-if="contentsDocumentStore.documentsFetched">
    <div>
      <div class="flex items-center justify-between py-4">
        <div class="flex gap-4">
          <Input
            class="min-w-64 max-w-md"
            placeholder="Search..."
            aria-label="Search documents"
            @update:model-value="onGlobalFilterChange" />

          <Select
            aria-description="Language of the document"
            :aria-describedby="undefined"
            @update:model-value="onFilterChange($event, 'language')"
            v-model:model-value="filteredLanguage">
            <SelectTrigger class="min-w-40 bg-white">
              <SelectValue placeholder="Language" />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value="0">Any language</SelectItem>
                <SelectItem
                  v-for="(language, languageKey) in languages"
                  :key="languageKey"
                  :value="languageKey">
                  {{ language }}({{ languageKey }})
                </SelectItem>
              </SelectGroup>
            </SelectContent>
          </Select>

          <Select
            aria-description="Status of the document"
            :aria-describedby="undefined"
            @update:model-value="onFilterChange($event, 'status')"
            v-model:model-value="filteredStatus">
            <SelectTrigger class="min-w-40 bg-white">
              <SelectValue placeholder="Status" />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value="0">Any status</SelectItem>
                <SelectItem
                  v-for="(status, statusKey) in statuses"
                  :key="statusKey"
                  :value="statusKey">
                  {{ status }}
                </SelectItem>
              </SelectGroup>
            </SelectContent>
          </Select>
        </div>
      </div>

      <div class="rounded-t-md border">
        <Table class="color-bg rounded-lg shadow-sm text-sm">
          <TableHeader>
            <TableRow class="h-14">
              <TableHead class="text-center w-[5.5rem]">ID</TableHead>
              <TableHead>Document</TableHead>
              <TableHead class="text-center w-24">Created by</TableHead>
              <TableHead class="text-centerw-28">Updated</TableHead>
              <TableHead class="w-36">Status</TableHead>
              <TableHead class="w-10"></TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow v-if="contentsDocumentStore.isLoading">
              <TableCell :colspan="6">
                <div class="flex items-center space-x-4 p-4">
                  <Skeleton class="h-12 w-12" />
                  <div class="space-y-2 flex-1">
                    <Skeleton class="h-4 w-[250px]" />
                    <Skeleton class="h-4 w-[200px]" />
                  </div>
                  <Skeleton class="h-8 w-[100px]" />
                </div>
              </TableCell>
            </TableRow>

            <template v-if="table.getRowModel().rows?.length">
              <template
                v-for="row in table.getRowModel().rows"
                :key="row.id">
                <TableRow
                  :data-state="row.getIsSelected() && 'selected'"
                  class="h-14 hover:bg-muted/50 cursor-pointer"
                  :class="tableRowClass(row)"
                  @click="tableRowClicked(row, $event)">
                  <TableCell>
                    <div
                      class="flex flex-col items-center justify-center w-full gap-2 color-text-muted py-4 px-2 text-xs">
                      <div
                        class="flex justify-center items-center w-6 h-6 bg-yellow-50 border border-yellow-300 text-yellow-700">
                        <LucideFileEdit :size="20" />
                      </div>
                      {{ getIDString(row.original.id, '# CO') }}
                    </div>
                  </TableCell>
                  <TableCell>
                    <div class="flex flex-col self-stretch gap-1">
                      <div class="font-semibold flex items-center gap-2">
                        <span class="line-clamp-1">
                          {{ row.original.title }}
                        </span>
                        <div
                          class="flex h-4 py-0 px-1.5 justify-center items-center text-xs color-bg-elevated rounded-3xl color-text-muted uppercase">
                          {{ row.original.language }}
                        </div>
                        <div>
                          <div
                            class="relative flex items-center justify-center group">
                            <span
                              style="width: 16px; height: 16px"
                              :class="`overflow-hidden h-4 rounded-full fi fis fi-${(
                                row.original.country || ''
                              ).toLowerCase()}`"
                              :aria-label="`fi fi-${(
                                row.original.country || ''
                              ).toUpperCase()}`"></span>
                          </div>
                        </div>
                      </div>
                      <div class="flex items-center gap-2 color-text-muted">
                        <LucideFocus
                          :size="14"
                          class="shrink-0" />
                        <span class="line-clamp-1">
                          {{ row.original.focus_keyword }}
                        </span>
                      </div>
                      <div class="flex items-center gap-2 color-text-muted">
                        <LucideLink
                          :size="14"
                          class="shrink-0" />
                        <span class="line-clamp-1">
                          {{ row.original.tracked_page_url }}
                        </span>
                      </div>
                    </div>
                  </TableCell>
                  <TableCell>
                    <div
                      class="flex flex-col items-center justify-center w-full gap-2 color-text-muted py-4 px-2 text-xs">
                      <Avatar class="h-8 w-8">
                        <AvatarFallback :title="row.original.created_by_name">
                          {{ getInitials(row.original.created_by_name) }}
                        </AvatarFallback>
                      </Avatar>
                    </div>
                  </TableCell>

                  <TableCell>
                    <div>
                      {{ formatRelativeTime(row.original.created_at) }}
                    </div>
                  </TableCell>
                  <TableCell>
                    <div
                      class="inline-flex items-center gap-1 py-0.5 px-2 capitalize rounded-md"
                      :class="{
                        'bg-green-50 text-green-700':
                          row.original.status === 'completed',
                        'bg-yellow-50 text-yellow-700':
                          row.original.status === 'draft'
                      }">
                      <LucideCheckCircle2
                        v-if="row.original.status === 'completed'"
                        :size="14" />
                      <LucideCircleDotDashed
                        v-if="row.original.status === 'draft'"
                        :size="14" />
                      {{ row.original.status }}
                    </div>
                  </TableCell>
                  <TableCell class="w-10">
                    <div class="flex">
                      <DropdownMenu>
                        <DropdownMenuTrigger as-child>
                          <Button
                            :variant="'ghost'"
                            class="h-8 w-8 p-0"
                            aria-label="Actions">
                            <LucideMoreHorizontal class="w-4 h-4" />
                          </Button>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent>
                          <DropdownMenuItem
                            @click="documentToDelete.value = row.original"
                            class="text-red-600">
                            <LucideTrash class="mr-2 h-4 w-4" />
                            Delete
                          </DropdownMenuItem>
                        </DropdownMenuContent>
                      </DropdownMenu>
                    </div>
                  </TableCell>
                </TableRow>
                <TableRow v-if="row.getIsExpanded()">
                  <TableCell :colspan="row.getAllCells().length">
                    {{ JSON.stringify(row.original) }}
                  </TableCell>
                </TableRow>
              </template>
            </template>

            <TableRow
              v-if="
                !table.getRowModel().rows?.length &&
                !contentsDocumentStore.isCreatingDocument
              ">
              <TableCell
                :colspan="6"
                class="h-24 text-center">
                No results.
              </TableCell>
            </TableRow>
          </TableBody>
        </Table>
      </div>
      <div
        class="flex items-center justify-between space-x-2 py-4 border rounded-b-lg">
        <div class="space-x-2"></div>
        <div class="space-x-2">
          <Button
            variant="ghost"
            size="sm"
            aria-label="Previous page"
            :disabled="!table.getCanPreviousPage()"
            @click="table.previousPage()">
            <LucideChevronLeft />
          </Button>
          <Button
            variant="ghost"
            size="sm"
            aria-label="Next page"
            :disabled="!table.getCanNextPage()"
            @click="table.nextPage()">
            <LucideChevronRight />
          </Button>
        </div>
      </div>
    </div>
  </div>
  <DocumentIndexDataTableSkeleton v-else />

  <Dialog
    :open="!!documentToDelete"
    @update:open="documentToDelete = null">
    <DialogContent>
      <DialogHeader>
        <DialogTitle>Delete Document</DialogTitle>
        <DialogDescription>
          {{ dialogDescription }}
        </DialogDescription>
      </DialogHeader>
      <DialogFooter>
        <Button
          variant="outline"
          @click="documentToDelete = null">
          Cancel
        </Button>
        <Button
          variant="destructive"
          @click="confirmDelete">
          Delete
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import {
  createColumnHelper,
  getCoreRowModel,
  useVueTable,
  type ExpandedState,
  type SortingState,
  type VisibilityState,
  type PaginationState,
  type TableOptions,
  type ColumnDef,
  type Row
} from '@tanstack/vue-table'
import {
  LucideChevronLeft,
  LucideChevronRight,
  LucideMoreHorizontal,
  LucideTrash,
  LucideCheckCircle2,
  LucideXCircle,
  LucideLoader2,
  LucideCircle,
  LucideFileEdit,
  LucideFocus,
  LucideLink,
  LucideCircleDotDashed
} from 'lucide-vue-next'

import { useDocumentStore } from '~/store/document'
import { useToast } from '~/components/ui/toast'
import { useHead } from '#imports'
import { navigateTo } from '#app'
import Skeleton from '~/components/ui/skeleton/Skeleton.vue'
import { Avatar, AvatarFallback } from '~/components/ui/avatar'
import { useApi } from '~/composables/useApi'

import Button from '../ui/button/Button.vue'
import { languages, statuses } from '~/constants/general'
import { useContentsStore } from '~/store/contents'

const documentToDelete = ref<ApiDocument | null>(null)

// Add flag-icons CSS
useHead({
  link: [
    {
      rel: 'stylesheet',
      href: 'https://cdn.jsdelivr.net/gh/lipis/flag-icons@6.11.0/css/flag-icons.min.css'
    }
  ]
})

interface TaskChainState {
  progress: number
  current_task: string | null
  errors: Array<{ task: string; error: string; timestamp: string }>
  started_at?: string
  updated_at?: string
  tasks?: Record<string, { completed: boolean }>
  task_details?: {
    main_task: string
    description: string
    sub_step: string
    sub_progress: number
    updated_at: string
  }
}

interface BriefMetadata {
  target_url?: string
  completed_at?: string
  serp_results?: number
  processing_time?: number
  target_keywords?: string[]
  error?: string
  failed_at?: string
  processing_progress?: number
  current_task?: string
  errors?: Array<{ task: string; error: string; timestamp: string }>
  task_chain?: TaskChainState
  // Legacy fields
  competitors?: string[]
  content_goals?: string[]
  target_region?: string
  market_segment?: string
  target_audience?: string
  created_by_name?: string
}

interface ApiDocument {
  id: string
  tenant_id: number
  title: string
  description: string
  status: string
  priority: number
  focus_keyword: string
  brief_metadata: BriefMetadata
  country: string
  language: string
  url: string | null
  created_by_name?: string
  tracked_page_url?: string | null
  created_at: string
  page_type: string
  is_deleted: boolean
}

interface TableRow {
  original: ApiDocument
  getValue: (key: string) => string | null
}

const { data: userData } = await useFetch('/api/user-data')
const TENANT_FILTER_KEY = 'tenant_filter'

const contentsDocumentStore = useContentsStore()
const { toast } = useToast()
const api = useApi()

// Add polling mechanism for document processing
const pollingInterval = ref<number | null>(null)
const processingDocumentIds = ref<Set<string>>(new Set())

// Add a reactive reference to track document statuses and progress
const documentStatuses = ref<Record<string, string>>({})
const documentProgress = ref<Record<string, number>>({})
const highestCompletedTasksCount = ref<Record<string, number>>({})

const documentTasks = ref<
  Record<
    string,
    {
      currentTask: string
      completedTasks: number
      totalTasks: number
    }
  >
>({})

const tenantID = ref('')
const filteredLanguage = ref('')
const filteredStatus = ref('')

// Initialize document statuses on mount
onMounted(async () => {
  await contentsDocumentStore.fetchContentDocuments()
})

const pagination = ref<PaginationState>({
  pageIndex: 0,
  pageSize: 15
})

const tableOptions: TableOptions<ApiDocument> = {
  get data() {
    return contentsDocumentStore.contentDocuments
  },
  manualPagination: true,
  get pageCount() {
    return Math.ceil(
      contentsDocumentStore.paginationStatus.total / pagination.value.pageSize
    )
  },
  getCoreRowModel: getCoreRowModel(),

  onPaginationChange: (updater) => {
    const newPagination =
      typeof updater === 'function' ? updater(pagination.value) : updater
    pagination.value = newPagination

    contentsDocumentStore.fetchContentDocuments({
      pageIndex: newPagination.pageIndex,
      pageSize: newPagination.pageSize
    })
  },

  state: {
    get pagination() {
      return pagination.value
    }
  }
}

const table = ref(useVueTable(tableOptions))

const onGlobalFilterChange = (value: string | number) => {
  const filters = contentsDocumentStore.documentFilterParameters.filters
  if (value === '') {
    delete filters['search']
  } else {
    filters['search'] = value
  }
  contentsDocumentStore.fetchContentDocuments({
    filters: filters
  })
}

const onFilterChange = (value: string | number, key: string) => {
  console.log(value)
  const filters = contentsDocumentStore.documentFilterParameters.filters
  if (value === '') {
    delete filters[key]
  } else {
    filters[key] = value
  }
  contentsDocumentStore.fetchContentDocuments({
    filters: filters
  })
}

const onTenantFilterChange = (value: string | number) => {
  tenantID.value = value
  const filters = contentsDocumentStore.documentFilterParameters.filters
  if (value === '0') {
    delete filters['tenant_id']
  } else {
    filters['tenant_id'] = value
  }
  const numericValue = typeof value === 'string' ? parseInt(value) : value
  localStorage.setItem(TENANT_FILTER_KEY, String(numericValue))
  contentsDocumentStore.fetchContentDocuments({
    filters: filters
  })
  pagination.value.pageIndex = 0
}

const confirmDelete = async () => {
  if (!documentToDelete.value?.id) return

  try {
    const success = await contentsDocumentStore.deleteContentDocument(
      documentToDelete.value.id
    )
    if (success) {
      await contentsDocumentStore.fetchContentDocuments()
      toast({
        title: 'Success',
        description: 'Document deleted successfully'
      })
      documentToDelete.value = null
    } else {
      throw new Error('Failed to delete document')
    }
  } catch (error) {
    console.error('Error deleting document:', error)
    toast({
      title: 'Error',
      description: 'Failed to delete document',
      variant: 'destructive'
    })
  }
}

const dialogDescription = computed(() => {
  if (!documentToDelete.value) return ''
  return `Are you sure you want to delete "${documentToDelete.value.title}"? This action cannot be undone.`
})

const documentCreated = async (document_id: string, tenant_id?: string) => {
  console.log(`[DEBUG] Document created with ID: ${document_id}`)
}

const tableRowClicked = (row: Row<ApiDocument>, event: Event) => {
  console.log(event, row)
  if ((event.target as HTMLElement).closest('button')) {
    return
  }

  navigateTo(`/content/${row.original.id.toString()}`)
}

const tableRowClass = (row: Row<ApiDocument>) => {
  if (row.original.status === 'processing') {
    return 'dark:bg-blue-950/10 cursor-wait'
  } else if (row.original.status === 'failed') {
    return 'cursor-not-allowed'
  } else if (row.original.status === 'completed') {
    return 'cursor-pointer'
  }
}
</script>

<template>
  <div v-if="store.documentsFetched">
    <div>
      <div class="flex items-center justify-between py-4">
        <div class="flex gap-4">
          <Input
            class="min-w-64 max-w-md"
            placeholder="Search..."
            aria-label="Search documents"
            v-model="searchQuery"
            @update:model-value="onGlobalFilterChange" />

          <!-- Tenant Filter (for both modes) -->
          <Select
            aria-description="Team of the brief"
            :aria-describedby="undefined"
            @update:model-value="onTenantFilterChange"
            :modelValue="tenantID"
            v-if="
              documentStore.tenants.length > 1 ||
              (userData && userData.is_superuser === true)
            ">
            <SelectTrigger class="min-w-64 color-bg">
              <SelectValue placeholder="Select the team" />
            </SelectTrigger>
            <SelectContent>
              <SelectGroup>
                <SelectItem value="0">Any team</SelectItem>
                <SelectItem
                  v-for="tenant in documentStore.tenants"
                  :key="tenant.id"
                  :value="tenant.id.toString()">
                  {{ tenant.name }}
                  ({{ tenant.domain }})
                </SelectItem>
              </SelectGroup>
            </SelectContent>
          </Select>

          <!-- Language Filter (for both modes) -->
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
                  :value="String(languageKey)">
                  {{ language }}({{ languageKey }})
                </SelectItem>
              </SelectGroup>
            </SelectContent>
          </Select>

          <!-- Status Filter (for both modes) -->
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
                  :value="String(statusKey)">
                  {{ status }}
                </SelectItem>
              </SelectGroup>
            </SelectContent>
          </Select>
        </div>
      </div>

      <div class="rounded-md border">
        <Table class="color-bg rounded-lg shadow-sm text-sm">
          <TableHeader>
            <TableRow class="h-14">
              <TableHead class="text-center w-[5.5rem]">ID</TableHead>
              <TableHead>Document</TableHead>
              <TableHead class="text-center w-24">Created by</TableHead>
              <TableHead
                class="text-center w-24"
                v-if="mode === 'seo_brief'">
                Team
              </TableHead>
              <TableHead class="text-centerw-28">Updated</TableHead>
              <TableHead class="w-36">Status</TableHead>
              <TableHead class="w-10"></TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow v-if="store.isLoading && !store.documentsFetched">
              <TableCell :colspan="mode === 'seo_brief' ? 7 : 6">
                <div class="flex items-center space-x-4 p-4">
                  <Skeleton class="h-12 w-12" />
                  {{ store.isLoading }} {{ store.documentsFetched }}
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
                :key="`${row.original.id}-${row.original.status}-${row.original.updated_at}`">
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
                      {{
                        getIDString(
                          String(row.original.id),
                          mode === 'seo_brief' ? '# SB' : '# CO'
                        )
                      }}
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
                      <div
                        class="flex items-center gap-2 color-text-muted group">
                        <LucideLink
                          :size="14"
                          class="shrink-0" />
                        <span class="line-clamp-1">
                          {{ row.original.tracked_page_url }}
                        </span>
                        <button
                          class="invisible group-hover:visible"
                          @click="
                            copyToClipboard(row.original.tracked_page_url || '')
                          ">
                          <LucideCopy :size="14" />
                        </button>
                      </div>
                    </div>
                  </TableCell>
                  <TableCell>
                    <div
                      class="flex flex-col items-center justify-center w-full gap-2 color-text-muted py-4 px-2 text-xs">
                      <Avatar class="h-8 w-8">
                        <AvatarFallback
                          :title="row.original.created_by_name || ''">
                          {{ getInitials(row.original.created_by_name || '') }}
                        </AvatarFallback>
                      </Avatar>
                    </div>
                  </TableCell>
                  <TableCell v-if="mode === 'seo_brief'">
                    <div>
                      {{ getTenantName(row.original.tenant_id) }}
                    </div>
                  </TableCell>
                  <TableCell
                    v-if="
                      row.original.status !== 'processing' &&
                      row.original.status !== 'running'
                    ">
                    <div>
                      {{ formatRelativeTime(row.original.updated_at) }}
                    </div>
                  </TableCell>
                  <TableCell
                    v-if="
                      row.original.status !== 'processing' &&
                      row.original.status !== 'running'
                    ">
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
                  <TableCell
                    class="w-10"
                    v-if="
                      row.original.status !== 'processing' &&
                      row.original.status !== 'running'
                    ">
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
                            @click="documentToDelete = row.original"
                            class="text-red-600">
                            <LucideTrash class="mr-2 h-4 w-4" />
                            Delete
                          </DropdownMenuItem>
                        </DropdownMenuContent>
                      </DropdownMenu>
                    </div>
                  </TableCell>

                  <TableCell
                    :colspan="3"
                    class="py-2"
                    v-if="
                      row.original.status === 'processing' ||
                      row.original.status === 'running'
                    ">
                    <ProcessingStatus
                      :status="row.original.status"
                      :progress="
                        documentProgress[row.original.id.toString()] || 0
                      "
                      :currentTask="
                        documentTasks[row.original.id.toString()]
                          ?.currentTask || ''
                      "
                      :taskInfo="documentTasks[row.original.id.toString()]"
                      :compact="true"
                      :showSteps="false"
                      :showActions="false"
                      :showLabel="true" />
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
              v-if="!table.getRowModel().rows?.length && !isCreatingDocument">
              <TableCell
                :colspan="mode === 'seo_brief' ? 7 : 6"
                class="h-24 text-center">
                No results.
              </TableCell>
            </TableRow>
          </TableBody>
        </Table>
        <div class="flex items-center justify-end space-x-2 border-t p-4">
          <div
            class="flex items-center justify-end space-x-2 text-sm text-muted-foreground">
            Page
            {{ pagination.pageIndex + 1 }} of
            {{
              Math.ceil(
                selectedStore.paginationStatus.total / pagination.pageSize
              )
            }}
          </div>

          <div class="flex items-center justify-end space-x-2">
            <div class="flex items-center gap-1 text-sm">
              <Button
                variant="outline"
                size="sm"
                aria-label="Previous page"
                class="h-7 w-7 p-0"
                :disabled="!table.getCanPreviousPage()"
                @click="table.firstPage()">
                <LucideChevronFirst class="w-4 h-4 text-muted-foreground" />
              </Button>
              <Button
                variant="outline"
                size="sm"
                aria-label="Previous page"
                class="h-7 w-7 p-0"
                :disabled="!table.getCanPreviousPage()"
                @click="table.previousPage()">
                <LucideChevronLeft class="w-4 h-4 text-muted-foreground" />
              </Button>
              <Button
                variant="outline"
                size="sm"
                aria-label="Next page"
                class="h-7 w-7 p-0"
                :disabled="!table.getCanNextPage()"
                @click="table.nextPage()">
                <LucideChevronRight class="w-4 h-4 text-muted-foreground" />
              </Button>
              <Button
                variant="outline"
                size="sm"
                aria-label="Previous page"
                class="h-7 w-7 p-0"
                :disabled="!table.getCanNextPage()"
                @click="table.lastPage()">
                <LucideChevronLast class="w-4 h-4 text-muted-foreground" />
              </Button>
            </div>
          </div>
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
  FlexRender,
  getCoreRowModel,
  getExpandedRowModel,
  getFilteredRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useVueTable,
  type ColumnFiltersState,
  type ExpandedState,
  type SortingState,
  type VisibilityState,
  type PaginationState,
  type TableOptions,
  type ColumnDef,
  type Row
} from '@tanstack/vue-table'
import { cn, valueUpdater } from '~/lib/utils'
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
  LucideCircleDotDashed,
  LucideCopy,
  LucideChevronFirst,
  LucideChevronLast
} from 'lucide-vue-next'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger
} from '~/components/ui/dropdown-menu'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle
} from '~/components/ui/dialog'
import { useDocumentStore } from '~/store/document'
import { useContentsStore } from '~/store/contents'
import { useToast } from '~/components/ui/toast'
import { useHead } from '#imports'
import { navigateTo } from '#app'
import CreateForm from '~/components/Document/CreateForm.vue'
import Skeleton from '~/components/ui/skeleton/Skeleton.vue'
import { Avatar, AvatarFallback } from '~/components/ui/avatar'
import { useApi } from '~/composables/useApi'
import DocumentIndexDataTableCellStatus from './IndexDataTable/Cell/Status.vue'
import DocumentIndexDataTableCellTitle from './IndexDataTable/Cell/Title.vue'
import DocumentIndexDataTableCellURL from './IndexDataTable/Cell/URL.vue'
import ProcessingStatus from './ProcessingStatus.vue'
import Button from '../ui/button/Button.vue'
import { eventbus } from '~/utils/eventbus'
import { getIDString, getInitials, formatRelativeTime } from '~/utils'
import { languages, statuses } from '~/constants/general'

// Props
const props = defineProps<{
  mode?: 'seo_brief' | 'content_optimizer'
}>()

const mode = ref(props.mode || 'seo_brief')

// Watch for prop changes
watch(
  () => props.mode,
  (newMode) => {
    if (newMode) {
      mode.value = newMode
    }
  },
  { immediate: true }
)

const columnHelper = createColumnHelper<ApiDocument>()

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

interface LanguageMap {
  [key: string]: string
}

const languageMap: LanguageMap = {
  de: 'German',
  en: 'English',
  cs: 'Czech'
}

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
  id: string | number
  tenant_id: number
  title: string
  description?: string
  status: string
  priority?: number
  focus_keyword: string
  brief_metadata?: BriefMetadata
  country: string
  language: string
  url?: string | null
  created_by_name?: string
  tracked_page_url?: string | null
  created_at: string
  updated_at: string
  page_type?: string
  is_deleted?: boolean
  brief_id?: number
  page_snapshot_id?: number
}

interface TableRow {
  original: ApiDocument
  getValue: (key: string) => string | null
}

const { data: userData } = (await useFetch('/api/user-data')) as {
  data: Ref<{ is_superuser?: boolean }>
}
const TENANT_FILTER_KEY = 'tenant_filter'

const documentStore = useDocumentStore()
const contentsStore = useContentsStore()

const selectedStore = computed(() =>
  mode.value === 'seo_brief' ? documentStore : contentsStore
)

const { toast } = useToast()
const api = useApi()

// Use the appropriate store based on mode
const store = computed(() =>
  mode.value === 'seo_brief' ? documentStore : contentsStore
)

// Computed property for isCreatingDocument
const isCreatingDocument = computed(() => {
  if (mode.value === 'seo_brief') {
    return documentStore.isCreatingDocument
  } else {
    return false // contentsStore doesn't have this property
  }
})

// Use reactive state from store for progress and tasks
const documentProgress = computed(() => {
  if (mode.value === 'seo_brief') {
    return documentStore.documentProgress
  } else {
    return contentsStore.documentProgress
  }
})
const documentTasks = computed(() => {
  if (mode.value === 'seo_brief') {
    return documentStore.documentTasks
  } else {
    return contentsStore.documentTasks
  }
})

const tenantID = ref('')
const filteredLanguage = ref('')
const filteredStatus = ref('')
const searchQuery = ref('')

// Helper function to get current filter state
const getCurrentFilters = () => {
  const filters: Record<string, any> = {}

  // Add search filter if present
  if (searchQuery.value && searchQuery.value !== '') {
    filters.search = searchQuery.value
  }

  // Add tenant filter if not "Any team"
  if (tenantID.value && tenantID.value !== '0') {
    filters.tenant_id = tenantID.value
  }

  // Add language filter if not "Any language"
  if (filteredLanguage.value && filteredLanguage.value !== '0') {
    filters.language = filteredLanguage.value
  }

  // Add status filter if not "Any status"
  if (filteredStatus.value && filteredStatus.value !== '0') {
    filters.status = filteredStatus.value
  }

  return filters
}

// Watch for mode changes and refetch data
watch(
  mode,
  async (newMode, oldMode) => {
    if (newMode !== oldMode) {
      console.log(`[DEBUG] Mode changed from ${oldMode} to ${newMode}`)

      // Don't reset filters - keep them persistent across mode switches
      // filteredLanguage.value = ''
      // filteredStatus.value = ''
      // tenantID.value = ''

      // Reset pagination
      pagination.value.pageIndex = 0

      // Initialize tenant filter for both modes (only if not already set)
      if (newMode === 'content_optimizer' && !tenantID.value) {
        const tenantLSValue = getTenantFilter()
        let defaultTenantId =
          documentStore.tenants.find((e) => e.selected === true)?.id ?? null
        if (tenantLSValue != null) {
          defaultTenantId = tenantLSValue === 0 ? null : tenantLSValue
        }
        tenantID.value = defaultTenantId ? defaultTenantId.toString() : '0'
      }

      // Initialize language and status filters for SEO Brief mode (only if not already set)
      if (newMode === 'seo_brief' && !filteredLanguage.value) {
        filteredLanguage.value = ''
      }
      if (newMode === 'seo_brief' && !filteredStatus.value) {
        filteredStatus.value = ''
      }

      // Initialize search query from current store state (only if not already set)
      if (!searchQuery.value) {
        const currentFilters =
          newMode === 'seo_brief'
            ? (documentStore.documentFilterParameters.filters as Record<
                string,
                any
              >)
            : (contentsStore.documentFilterParameters.filters as Record<
                string,
                any
              >)

        if (currentFilters.search) {
          searchQuery.value = String(currentFilters.search)
        }
      }

      // Fetch data for the new mode with current filters
      if (newMode === 'seo_brief') {
        await documentStore.fetchDocuments({
          filters: getCurrentFilters()
        })
      } else {
        await contentsStore.fetchContentDocuments({
          filters: getCurrentFilters()
        })
      }
    }
  },
  { immediate: false }
)

// Clean up on component unmount
onUnmounted(() => {
  if (mode.value === 'seo_brief') {
    eventbus.off('documentCreated', documentCreated as any)
  } else {
    eventbus.off('contentDocumentCreated', contentDocumentCreated as any)
  }
})

// Initialize document statuses on mount
onMounted(async () => {
  // Fetch tenants for both modes (needed for tenant filter)
  await documentStore.fetchTenants()

  if (mode.value === 'seo_brief') {
    eventbus.on('documentCreated', documentCreated as any)

    const tenantLSValue = getTenantFilter()
    // Set the default tenant ID
    let defaultTenantId =
      documentStore.tenants.find((e) => e.selected === true)?.id ?? null
    if (tenantLSValue != null) {
      defaultTenantId = tenantLSValue === 0 ? null : tenantLSValue
    }

    tenantID.value = defaultTenantId ? defaultTenantId.toString() : '0'

    // Initialize search query from store state
    const currentFilters = documentStore.documentFilterParameters
      .filters as Record<string, any>
    if (currentFilters.search) {
      searchQuery.value = String(currentFilters.search)
    }

    if (tenantID.value == '0') {
      await documentStore.fetchDocuments({
        filters: getCurrentFilters()
      })
    } else {
      await documentStore.fetchDocuments({
        filters: { ...getCurrentFilters(), tenant_id: tenantID.value }
      })
    }

    documentStore.initializePolling()

    // Update column visibility based on tenant count and superuser status
    columnVisibility.value = {
      ...columnVisibility.value,
      tenant_id:
        documentStore.tenants.length > 1 ||
        (userData.value && userData.value.is_superuser === true)
    }
  } else {
    // Content optimizer mode
    eventbus.on('contentDocumentCreated', contentDocumentCreated as any)

    // Initialize search query from store state
    const currentFilters = contentsStore.documentFilterParameters
      .filters as Record<string, any>
    if (currentFilters.search) {
      searchQuery.value = String(currentFilters.search)
    }

    await contentsStore.fetchContentDocuments({
      filters: getCurrentFilters()
    })
  }
})

const sorting = ref<SortingState>([])
// Initialize column visibility with tenant_id column hidden by default
const columnVisibility = ref<VisibilityState>({
  tenant_id:
    documentStore.tenants.length > 1 ||
    (userData.value && userData.value.is_superuser === true)
})
const rowSelection = ref({})
const expanded = ref<ExpandedState>({})

interface StatusIconMap {
  completed: typeof LucideCheckCircle2
  processing: typeof LucideLoader2
  failed: typeof LucideXCircle
  not_started: typeof LucideCircle
  [key: string]: typeof LucideCircle
}

const getStatusIcon = (status: string) => {
  const statusMap: StatusIconMap = {
    completed: LucideCheckCircle2,
    processing: LucideLoader2,
    failed: LucideXCircle,
    not_started: LucideCircle
  }
  return statusMap[status.toLowerCase()]
}

const pagination = ref<PaginationState>({
  pageIndex: 0,
  pageSize: 15
})

// Create a computed property for table data to ensure reactivity
// Return a new array reference to ensure Vue detects changes
const tableData = computed(() => {
  const docs =
    mode.value === 'seo_brief'
      ? documentStore.documents
      : contentsStore.contentDocuments
  // Return a new array reference to ensure reactivity
  return [...docs] as ApiDocument[]
})

const tableOptions: TableOptions<ApiDocument> = {
  get data() {
    return tableData.value
  },
  columns: [], // Empty columns array since we're using manual rendering
  manualPagination: true,
  get pageCount() {
    return Math.ceil(
      (mode.value === 'seo_brief'
        ? documentStore.paginationStatus.total
        : contentsStore.paginationStatus.total) / pagination.value.pageSize
    )
  },
  getCoreRowModel: getCoreRowModel(),

  onPaginationChange: (updater) => {
    const newPagination =
      typeof updater === 'function' ? updater(pagination.value) : updater
    pagination.value = newPagination

    if (mode.value === 'seo_brief') {
      documentStore.fetchDocuments({
        pageIndex: newPagination.pageIndex,
        pageSize: newPagination.pageSize
      })
    } else {
      contentsStore.fetchContentDocuments({
        pageIndex: newPagination.pageIndex,
        pageSize: newPagination.pageSize
      })
    }
  },

  state: {
    get pagination() {
      return pagination.value
    }
  }
}

const table = useVueTable(tableOptions)

const onGlobalFilterChange = (value: string | number) => {
  // Update local search query state
  searchQuery.value = String(value)

  const filters =
    mode.value === 'seo_brief'
      ? (documentStore.documentFilterParameters.filters as Record<string, any>)
      : (contentsStore.documentFilterParameters.filters as Record<string, any>)

  if (value === '') {
    delete filters['search']
  } else {
    filters['search'] = value
  }

  if (mode.value === 'seo_brief') {
    documentStore.fetchDocuments({
      filters: filters
    })
  } else {
    contentsStore.fetchContentDocuments({
      filters: filters
    })
  }
}

const onFilterChange = (value: string | number, key: string) => {
  const filters =
    mode.value === 'seo_brief'
      ? (documentStore.documentFilterParameters.filters as Record<string, any>)
      : (contentsStore.documentFilterParameters.filters as Record<string, any>)

  if (value === '' || value === '0') {
    delete filters[key]
  } else {
    filters[key] = value
  }

  if (mode.value === 'seo_brief') {
    documentStore.fetchDocuments({
      filters: filters
    })
  } else {
    contentsStore.fetchContentDocuments({
      filters: filters
    })
  }
}

const onTenantFilterChange = (value: string | number) => {
  tenantID.value = String(value)
  const filters =
    mode.value === 'seo_brief'
      ? (documentStore.documentFilterParameters.filters as Record<string, any>)
      : (contentsStore.documentFilterParameters.filters as Record<string, any>)

  if (value === '0') {
    delete filters['tenant_id']
  } else {
    filters['tenant_id'] = value
  }

  const numericValue = typeof value === 'string' ? parseInt(value) : value
  localStorage.setItem(TENANT_FILTER_KEY, String(numericValue))

  if (mode.value === 'seo_brief') {
    documentStore.fetchDocuments({
      filters: filters
    })
  } else {
    contentsStore.fetchContentDocuments({
      filters: filters
    })
  }

  pagination.value.pageIndex = 0
}

const confirmDelete = async () => {
  if (!documentToDelete.value?.id) return

  try {
    let success
    if (mode.value === 'seo_brief') {
      success = await documentStore.deleteDocument(
        documentToDelete.value.id.toString()
      )
      if (success) {
        await documentStore.fetchDocuments()
      }
    } else {
      success = await contentsStore.deleteContentDocument(
        Number(documentToDelete.value.id)
      )
      if (success) {
        await contentsStore.fetchContentDocuments()
      }
    }

    if (success) {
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

const reprocessDocument = async (document_id: string) => {
  try {
    console.log(`[DEBUG] Starting reprocessing for document ${document_id}`)
    const success = await documentStore.reprocessDocument(document_id)
    console.log(`[DEBUG] Reprocess success:`, success)
    return success
  } catch (error) {
    console.error('[DEBUG] Error reprocessing document:', error)
    toast({
      title: 'Error',
      description: 'Failed to reprocess document',
      variant: 'destructive'
    })
    return false
  }
}

const documentCreated = async (payload: {
  document_id: string
  tenant_id?: string
}) => {
  const { document_id, tenant_id } = payload
  console.log(`[DEBUG] Document created with ID: ${document_id}`)

  // Change tenant filter state
  if (tenant_id != undefined && tenant_id != tenantID.value) {
    tenantID.value = '0'
    onTenantFilterChange('0')
  }

  // Use store method to handle document creation and start processing
  await documentStore.handleDocumentCreated(document_id)
}

const contentDocumentCreated = async (payload: {
  document_id: string
  brief_id: string
}) => {
  const { document_id } = payload
  console.log(`[DEBUG] Content document created with ID: ${document_id}`)

  // Use store method to handle content document creation and start fake processing
  await contentsStore.handleContentDocumentCreated(document_id)
}

const tableRowClicked = (row: Row<ApiDocument>, event?: Event) => {
  if (event && (event.target as HTMLElement).closest('button')) {
    return
  }

  if (mode.value === 'seo_brief') {
    if (['completed', 'draft'].includes(row.original.status)) {
      navigateTo(`/documents/${row.original.id.toString()}`)
    }
  } else {
    navigateTo(`/content/${row.original.id.toString()}`)
  }
}

const getTenantName = (id: number) => {
  const tenant = documentStore.tenants.find((e) => e.id === id)
  return tenant ? tenant.name : '-'
}

const getTenantFilter = () => {
  const val = localStorage.getItem(TENANT_FILTER_KEY)
  return val !== null ? Number(val) : null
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

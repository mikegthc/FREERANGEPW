<template>
  <div>
    <div class="flex items-center justify-between py-4">
      <Input
        class="max-w-sm"
        placeholder="Search..."
        aria-label="Search documents"
        :model-value="globalFilter"
        @update:model-value="onGlobalFilterChange" />
      <CreateForm />
    </div>
    <div class="rounded-md border">
      <Table class="color-bg rounded-lg shadow-sm">
        <TableHeader>
          <TableRow
            v-for="headerGroup in table.getHeaderGroups()"
            :key="headerGroup.id"
            class="h-14">
            <TableHead
              v-for="header in headerGroup.headers"
              :key="header.id"
              :data-pinned="header.column.getIsPinned()"
              :class="
                cn(
                  {
                    'sticky bg-background/95': header.column.getIsPinned()
                  },
                  header.column.getIsPinned() === 'left' ? 'left-0' : 'right-0'
                )
              ">
              <FlexRender
                v-if="!header.isPlaceholder"
                :render="header.column.columnDef.header"
                :props="header.getContext()" />
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow v-if="documentStore.isCreatingDocument">
            <TableCell :colspan="columns.length">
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
                class="h-14 cursor-pointer hover:bg-muted/50"
                @click="navigateTo(`/documents/${row.original.id.toString()}`)">
                <TableCell
                  v-for="cell in row.getVisibleCells()"
                  :key="cell.id"
                  :data-pinned="cell.column.getIsPinned()"
                  :class="
                    cn(
                      {
                        'sticky bg-background/95': cell.column.getIsPinned()
                      },
                      cell.column.getIsPinned() === 'left'
                        ? 'left-0'
                        : 'right-0'
                    )
                  ">
                  <FlexRender
                    :render="cell.column.columnDef.cell"
                    :props="cell.getContext()" />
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
              !documentStore.isCreatingDocument
            ">
            <TableCell
              :colspan="columns.length"
              class="h-24 text-center">
              No results.
            </TableCell>
          </TableRow>
        </TableBody>
      </Table>
    </div>
    <div class="flex items-center justify-end space-x-2 py-4">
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
  type Cell,
  type Column
} from '@tanstack/vue-table'
import { Button } from '~/components/ui/button'
import { Badge } from '~/components/ui/badge'
import { cn, valueUpdater } from '~/lib/utils'
import {
  LucideChevronLeft,
  LucideChevronRight,
  LucideMoreHorizontal,
  LucideTrash,
  LucideFileText,
  LucideNewspaper,
  LucideShoppingBag,
  LucideRotateCw,
  LucideCheckCircle2,
  LucideXCircle,
  LucideLoader2,
  LucideCircle
} from 'lucide-vue-next'
import type { Document } from '~/types/document'
import type { Table, Row } from '@tanstack/vue-table'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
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
import { useToast } from '~/components/ui/toast'
import { useHead } from '#imports'
import { navigateTo } from '#app'
import CreateForm from '~/components/Document/CreateForm.vue'
import Skeleton from '~/components/ui/skeleton/Skeleton.vue'
import { onMounted, watch } from 'vue'
import { Avatar, AvatarFallback } from '~/components/ui/avatar'
import { useApi } from '~/composables/useApi'
import { Progress } from '@/components/ui/progress'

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
  progress: number;
  current_task: string | null;
  errors: Array<{task: string, error: string, timestamp: string}>;
  started_at?: string;
  updated_at?: string;
  tasks?: Record<string, boolean>;
}

interface BriefMetadata {
  target_url?: string;
  completed_at?: string;
  serp_results?: number;
  processing_time?: number;
  target_keywords?: string[];
  error?: string;
  failed_at?: string;
  processing_progress?: number;
  current_task?: string;
  errors?: Array<{task: string, error: string, timestamp: string}>;
  task_chain?: TaskChainState;
}

interface ApiDocument {
  id: string;
  tenant_id: number;
  title: string;
  description: string;
  status: string;
  priority: number;
  focus_keyword: string;
  brief_metadata: BriefMetadata;
  country: string;
  language: string;
  url: string | null;
  created_by_name?: string;
  tracked_page_url?: string | null;
  created_at: string;
  page_type: string;
  is_deleted: boolean;
}

interface TableRow {
  original: ApiDocument;
  getValue: (key: string) => string | null;
}

const columnFilters = ref<ColumnFiltersState>([])
const globalFilter = ref<string>('')
const pagination = ref<PaginationState>({
  pageIndex: 0,
  pageSize: 15
})

const documentStore = useDocumentStore()
const { toast } = useToast()
const api = useApi()

// Fetch documents when component mounts
onMounted(async () => {
  await documentStore.fetchDocuments()
})

// Watch for changes in documents and refresh table
watch(
  () => documentStore.documents,
  () => {
    table.value.getRowModel()
  },
  { deep: true }
)

const sorting = ref<SortingState>([])
const columnVisibility = ref<VisibilityState>({})
const rowSelection = ref({})
const expanded = ref<ExpandedState>({})

interface StatusIconMap {
  completed: typeof LucideCheckCircle2
  processing: typeof LucideLoader2
  failed: typeof LucideXCircle
  not_started: typeof LucideCircle
  [key: string]: typeof LucideCircle
}

interface StatusColorMap {
  completed: string
  processing: string
  failed: string
  not_started: string
  [key: string]: string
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

const getStatusColor = (status: string, metadata?: BriefMetadata) => {
  // If there are errors in metadata, show as failed regardless of status
  if (metadata?.task_chain?.errors && metadata.task_chain.errors.length > 0) {
    return 'bg-red-500'
  }

  const statusMap: StatusColorMap = {
    completed: 'bg-green-500',
    processing: 'bg-blue-500 animate-pulse',
    failed: 'bg-red-500',
    not_started: 'bg-gray-400'
  }
  return statusMap[status.toLowerCase()] || 'bg-gray-400'
}

const getProcessingInfo = (doc: ApiDocument) => {
  // Check for processing_progress directly in brief_metadata (set by our polling)
  if (doc.brief_metadata?.processing_progress !== undefined) {
    return {
      progress: doc.brief_metadata.processing_progress,
      currentTask: doc.brief_metadata.current_task,
      hasErrors: doc.brief_metadata.errors && doc.brief_metadata.errors.length > 0,
      firstError: doc.brief_metadata.errors && doc.brief_metadata.errors.length > 0 
        ? doc.brief_metadata.errors[0].error 
        : null
    }
  }

  // Fall back to task_chain if available
  const taskChain = doc.brief_metadata?.task_chain
  if (!taskChain) return null

  return {
    progress: taskChain.progress || 0,
    currentTask: taskChain.current_task,
    hasErrors: taskChain.errors && taskChain.errors.length > 0,
    firstError: taskChain.errors && taskChain.errors.length > 0 ? taskChain.errors[0].error : null
  }
}

const getInitials = (name: string) => {
  return name
    .split(' ')
    .map((word) => word[0])
    .join('')
    .toUpperCase()
    .slice(0, 2)
}

const columns: ColumnDef<ApiDocument>[] = [
  {
    accessorKey: 'status',
    header: () => h('div', { class: 'text-center color-text-muted' }, 'Status'),
    cell: ({ row }: { row: TableRow }) => {
      const doc = row.original
      const status = row.getValue('status') as string
      const statusColor = getStatusColor(status, doc.brief_metadata)
      const processingInfo = getProcessingInfo(doc)
      
      const tooltip = processingInfo?.hasErrors && processingInfo.firstError
        ? `Error: ${processingInfo.firstError}`
        : processingInfo?.currentTask
          ? `${processingInfo.currentTask} (${processingInfo.progress}%)`
          : status.charAt(0).toUpperCase() + status.slice(1)

      return h('div', { 
        class: 'flex items-center justify-center gap-2',
        title: tooltip
      }, [
        h('div', {
          class: `w-3 h-3 rounded-full ${statusColor}`
        }),
        status === 'processing' && processingInfo && h(Progress, {
          class: 'w-16',
          value: processingInfo.progress
        })
      ])
    }
  },
  {
    accessorKey: 'title',
    header: () =>
      h('div', { class: 'text-left color-text-muted pl-4' }, 'Name'),
    cell: ({ row }: { row: TableRow }) => {
      const doc = row.original
      const displayName = doc.title
      const DocumentIcon = getDocumentIcon(doc.page_type)

      return h('div', { class: 'flex items-center gap-3 pl-4' }, [
        h(DocumentIcon, {
          class: 'h-5 w-5 color-icon-muted flex-shrink-0',
          strokeWidth: 1,
          size: 20
        }),
        h(
          'div',
          {
            class: 'relative group'
          },
          [
            h(
              'a',
              {
                href: `/documents/${doc.id.toString()}`,
                class:
                  'hover:underline cursor-pointer font-medium max-w-[300px] truncate block',
                title: displayName
              },
              displayName
            ),
            h(
              'div',
              {
                class:
                  'absolute left-0 bottom-full mb-2 hidden group-hover:block bg-popover text-popover-foreground text-sm px-2 py-1 rounded shadow-md whitespace-nowrap z-50'
              },
              displayName
            )
          ]
        )
      ])
    }
  },
  {
    accessorKey: 'created_by_id',
    header: () =>
      h('div', { class: 'text-center color-text-muted' }, 'Author'),
    cell: ({ row }: { row: TableRow }) => {
      const doc = row.original
      const userName = doc.created_by_name || 'Unknown'

      return h('div', { class: 'flex items-center justify-center' }, [
        h(Avatar, { class: 'h-8 w-8' }, () => [
          h(AvatarFallback, { title: userName }, () => getInitials(userName))
        ])
      ])
    }
  },
  {
    accessorKey: 'tracked_page_url',
    header: () =>
      h('div', { class: 'text-left color-text-muted' }, 'Tracked URL'),
    cell: ({ row }: { row: TableRow }) => {
      const url = row.getValue('tracked_page_url') as string || row.original.brief_metadata?.target_url
      let displayUrl = 'Not set'
      
      if (url) {
        try {
          const parsedUrl = new URL(url)
          displayUrl = parsedUrl.pathname.replace(/^\//, '') || parsedUrl.hostname
          console.log('Parsed URL:', { original: url, display: displayUrl })
        } catch (e) {
          console.warn('Failed to parse URL:', url, e)
          displayUrl = url
        }
      } else {
        console.log('No URL found for row:', row.original)
      }

      return h('div', { class: 'text-left truncate max-w-[300px]' }, [
        url
          ? h(
              'a',
              {
                href: url,
                target: '_blank',
                class: 'hover:underline text-blue-600 dark:text-blue-400',
                title: url,
                onClick: (e) => e.stopPropagation()
              },
              displayUrl
            )
          : 'Not set'
      ])
    }
  },
  {
    accessorKey: 'focus_keyword',
    header: () =>
      h('div', { class: 'text-left color-text-muted' }, 'Focus Keyword'),
    cell: ({ row }: { row: TableRow }) => {
      const keyword = row.getValue('focus_keyword')
      return h(
        'div',
        {
          class: 'text-left text-sm color-text-muted'
        },
        keyword || ''
      )
    }
  },
  {
    accessorKey: 'page_type',
    header: () => h('div', { class: 'text-left color-text-muted' }, 'Type'),
    cell: ({ row }: { row: TableRow }) => {
      const pageType = row.getValue('page_type')
      return h(
        'div',
        {
          class: 'text-left text-sm color-text-muted capitalize'
        },
        pageType || ''
      )
    }
  },
  {
    accessorKey: 'country',
    header: () =>
      h('div', { class: 'text-center color-text-muted' }, 'Country'),
    cell: ({ row }: { row: TableRow }) => {
      const country = row.getValue('country')
      return h(
        'div',
        {
          class: 'relative flex items-center justify-center group cursor-help'
        },
        [
          h('span', {
            class: `fi fi-${(country || '').toLowerCase()}`,
            'aria-label': (country || '').toUpperCase()
          }),
          h(
            'div',
            {
              class:
                'absolute bottom-full mb-2 hidden group-hover:block bg-popover text-popover-foreground text-sm px-2 py-1 rounded shadow-md'
            },
            (country || '').toUpperCase()
          )
        ]
      )
    }
  },
  {
    accessorKey: 'language',
    header: () =>
      h('div', { class: 'text-center color-text-muted' }, 'Language'),
    cell: ({ row }: { row: TableRow }) => {
      const language = row.getValue('language') || ''
      return h(
        'div',
        {
          class: 'relative flex items-center justify-center group cursor-help'
        },
        [
          h(
            'span',
            {
              class: 'font-medium text-sm',
              'aria-label': languageMap[language] || ''
            },
            language.toUpperCase()
          ),
          h(
            'div',
            {
              class:
                'absolute bottom-full mb-2 hidden group-hover:block bg-popover text-popover-foreground text-sm px-2 py-1 rounded shadow-md whitespace-nowrap'
            },
            languageMap[language] || ''
          )
        ]
      )
    }
  },
  {
    accessorKey: 'created_at',
    header: () =>
      h('div', { class: 'text-left color-text-muted' }, 'Creation Date'),
    cell: ({ row }: { row: TableRow }) => {
      const created_at = row.getValue('created_at')
      const formattedDate = created_at ? new Date(created_at) : new Date()
      return h(
        'div',
        {
          class: 'text-left text-sm color-text-muted'
        },
        formattedDate.toLocaleDateString('de-DE')
      )
    }
  },
  {
    id: 'actions',
    header: () => h('div', { class: 'text-left color-text-muted' }, 'Actions'),
    cell: ({ row }: { row: TableRow }) => {
      const doc = row.original

      return h(
        'div',
        { class: 'flex justify-end pr-4', onClick: (e) => e.stopPropagation() },
        [
          h(
            DropdownMenu,
            {},
            {
              default: () => [
                h(DropdownMenuTrigger, { asChild: true }, () => [
                  h(
                    Button,
                    {
                      variant: 'ghost',
                      class: 'h-8 w-8 p-0',
                      'aria-label': 'Actions'
                    },
                    () => [h(LucideMoreHorizontal, { class: 'h-4 w-4' })]
                  )
                ]),
                h(DropdownMenuContent, { align: 'end' }, () => [
                  h(
                    DropdownMenuItem,
                    {
                      onClick: () => reprocessDocument(doc.id),
                      class: 'text-blue-600'
                    },
                    () => [
                      h(LucideRotateCw, { class: 'mr-2 h-4 w-4' }),
                      'Reprocess'
                    ]
                  ),
                  h(DropdownMenuSeparator),
                  h(
                    DropdownMenuItem,
                    {
                      onClick: () => (documentToDelete.value = doc),
                      class: 'text-red-600'
                    },
                    () => [
                      h(LucideTrash, { class: 'mr-2 h-4 w-4' }),
                      'Delete'
                    ]
                  )
                ])
              ]
            }
          )
        ]
      )
    }
  }
]

const tableOptions: TableOptions<ApiDocument> = {
  get data() {
    return documentStore.documents
  },
  columns,
  getCoreRowModel: getCoreRowModel(),
  getPaginationRowModel: getPaginationRowModel(),
  getSortedRowModel: getSortedRowModel(),
  getFilteredRowModel: getFilteredRowModel(),
  getExpandedRowModel: getExpandedRowModel(),
  onSortingChange: (updaterOrValue) => valueUpdater(updaterOrValue, sorting),
  onColumnFiltersChange: (updaterOrValue) =>
    valueUpdater(updaterOrValue, columnFilters),
  onColumnVisibilityChange: (updaterOrValue) =>
    valueUpdater(updaterOrValue, columnVisibility),
  onRowSelectionChange: (updaterOrValue) =>
    valueUpdater(updaterOrValue, rowSelection),
  onExpandedChange: (updaterOrValue) => valueUpdater(updaterOrValue, expanded),
  onPaginationChange: (updater) => {
    pagination.value =
      typeof updater === 'function' ? updater(pagination.value) : updater
  },
  state: {
    get sorting() {
      return sorting.value
    },
    get columnFilters() {
      return columnFilters.value
    },
    get columnVisibility() {
      return columnVisibility.value
    },
    get rowSelection() {
      return rowSelection.value
    },
    get expanded() {
      return expanded.value
    },
    get pagination() {
      return pagination.value
    }
  }
}

const table = ref(useVueTable(tableOptions))

const onGlobalFilterChange = (value: string | number) => {
  if (typeof value === 'string') {
    globalFilter.value = value
  }
}

const confirmDelete = async () => {
  if (!documentToDelete.value?.id) return

  try {
    const success = await documentStore.deleteDocument(
      documentToDelete.value.id.toString()
    )
    if (success) {
      await documentStore.fetchDocuments()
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

const getDocumentIcon = (pageType: string) => {
  const iconMap = {
    advisory: LucideFileText,
    blog: LucideNewspaper,
    product: LucideShoppingBag
  }
  return iconMap[pageType as keyof typeof iconMap] || LucideFileText
}

const dialogDescription = computed(() => {
  if (!documentToDelete.value) return ''
  return `Are you sure you want to delete "${documentToDelete.value.title}"? This action cannot be undone.`
})

const reprocessDocument = async (document_id: string) => {
  try {
    // Try to use the global processManager if available
    if (window && (window as any).processManager) {
      const success = await api.reprocessDocument(document_id)
      if (success) {
        // Just trigger the fetch but don't await it or treat it as callable
        documentStore.fetchDocuments()
        
        // Use the global processManager to show the processing UI
        ;(window as any).processManager.trackDocumentProcessing(document_id)
        return true
      }
      return false
    } else {
      // Fall back to the old behavior if processManager is not available
      const response = await api.reprocessDocument(document_id)
      if (response) {
        // Just trigger the fetch but don't await it or treat it as callable
        documentStore.fetchDocuments()
        return true
      }
      return false
    }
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
</script>

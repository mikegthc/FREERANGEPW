<template>
  <div>
    <div class="flex items-center justify-between py-4">
      <Input
        class="max-w-sm"
        placeholder="Search..."
        aria-label="Search documents"
        :model-value="globalFilter"
        @update:model-value="onGlobalFilterChange" />
      <CreateForm @document-created="documentCreated" />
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
                :class="[
                  'h-14 cursor-pointer hover:bg-muted/50',
                  row.original.status === 'processing'
                    ? 'bg-blue-50/50 dark:bg-blue-950/10'
                    : '',
                  row.original.status === 'failed'
                    ? 'border-l-4 border-red-700'
                    : row.original.status === 'completed'
                    ? 'border-l-4 '
                    : ''
                ]"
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
  type Column,
  type FilterFn,
  type Row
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
import type { Table } from '@tanstack/vue-table'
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
import { onMounted, watch, onUnmounted } from 'vue'
import { Avatar, AvatarFallback } from '~/components/ui/avatar'
import { useApi } from '~/composables/useApi'
import { Progress } from '@/components/ui/progress'
import { Alert, AlertDescription, AlertTitle } from '~/components/ui/alert'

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
  tasks?: Record<string, boolean>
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

const columnFilters = ref<ColumnFiltersState>([])
const globalFilter = ref<string>('')
const pagination = ref<PaginationState>({
  pageIndex: 0,
  pageSize: 15
})

const documentStore = useDocumentStore()
const { toast } = useToast()
const api = useApi()

// Add polling mechanism for document processing
const pollingInterval = ref<number | null>(null)
const processingDocumentIds = ref<Set<string>>(new Set())

// Add a reactive reference to track document statuses
const documentStatuses = ref<Record<string, string>>({})

// Helper function to update document status
const updateDocumentStatus = (docId: string, newStatus: string) => {
  const docIndex = documentStore.documents.findIndex((doc) => doc.id === docId)
  if (docIndex !== -1) {
    console.log(
      `[DEBUG] Updating document ${docId} status from ${documentStore.documents[docIndex].status} to ${newStatus}`
    )
    documentStore.documents[docIndex].status = newStatus
    // Also update our reactive reference
    documentStatuses.value[docId] = newStatus
    console.log(
      `[DEBUG] Document status after update: ${documentStore.documents[docIndex].status}`
    )
    return true
  }
  console.log(
    `[DEBUG] Document ${docId} not found in store, cannot update status`
  )
  return false
}

// Start polling for document updates
const startPolling = () => {
  // Poll every 2 seconds (reduced from 3 seconds)
  if (!pollingInterval.value) {
    pollingInterval.value = window.setInterval(pollDocumentUpdates, 4000)
    console.log('[DEBUG] Started polling for document updates')
  }
}

// Poll for document updates
const pollDocumentUpdates = async () => {
  if (processingDocumentIds.value.size === 0) {
    stopPolling()
    return
  }

  console.log(
    '[DEBUG] Polling for document updates, tracking:',
    Array.from(processingDocumentIds.value)
  )

  // Check the current status of all documents in the processing queue
  for (const docId of Array.from(processingDocumentIds.value)) {
    const docIndex = documentStore.documents.findIndex(
      (doc) => doc.id === docId
    )
    if (docIndex !== -1) {
      console.log(
        `[DEBUG] Document ${docId} current status before API call:`,
        documentStore.documents[docIndex].status
      )
      console.log(
        `[DEBUG] Document ${docId} current status in reactive ref:`,
        documentStatuses.value[docId]
      )
    }
  }

  // Track completed documents to show a single toast at the end
  const completedDocs: string[] = []
  const failedDocs: string[] = []

  // Check each processing document individually using the processing-status endpoint
  const statusChecks = Array.from(processingDocumentIds.value).map(
    async (docId) => {
      try {
        // Use the API to get the processing status for this specific document
        const status = await api.getProcessingStatus(docId)

        console.log(`[DEBUG] Status for document ${docId}:`, status)

        if (!status) {
          console.log(`[DEBUG] No status returned for document ${docId}`)
          return
        }

        // Find the document in the store
        const docIndex = documentStore.documents.findIndex(
          (doc) => doc.id === docId.toString()
        )
        if (docIndex === -1) {
          console.log(`[DEBUG] Document ${docId} not found in store`)
          return
        }

        const doc = documentStore.documents[docIndex]
        console.log(
          `[DEBUG] Current status for document ${docId}:`,
          documentStatuses.value[docId]
        )

        // Update document status based on the processing status response
        if (
          status.status === 'completed' ||
          status.status === 'completed_with_warnings'
        ) {
          console.log(
            `[DEBUG] Document ${docId} completed, updating status to ${status.status}`
          )
          // Document is completed - use the helper function
          updateDocumentStatus(docId, status.status)
          processingDocumentIds.value.delete(docId)
          completedDocs.push(doc.title)
        } else if (status.status === 'failed') {
          console.log(`[DEBUG] Document ${docId} failed, updating status`)
          // Document failed - use the helper function
          updateDocumentStatus(docId, 'failed')
          processingDocumentIds.value.delete(docId)
          failedDocs.push(doc.title)
        } else {
          console.log(
            `[DEBUG] Document ${docId} still processing, status: ${status.status}`
          )
        }
      } catch (error) {
        console.error(
          `[DEBUG] Error checking status for document ${docId}:`,
          error
        )
      }
    }
  )

  // Wait for all status checks to complete
  await Promise.all(statusChecks)

  // Force table to refresh
  table.value.getRowModel()
  console.log('[DEBUG] Table refreshed after status updates')

  // Check if the document status is properly reflected in the table
  for (const docId of Array.from(processingDocumentIds.value)) {
    console.log(
      `[DEBUG] Document ${docId} status in reactive ref after refresh:`,
      documentStatuses.value[docId]
    )
    const docIndex = documentStore.documents.findIndex(
      (doc) => doc.id === docId.toString()
    )
    if (docIndex !== -1) {
      console.log(
        `[DEBUG] Document ${docId} status in store after refresh:`,
        documentStore.documents[docIndex].status
      )
    }
  }

  // Also check completed documents
  for (const title of completedDocs) {
    const doc = documentStore.documents.find((doc) => doc.title === title)
    if (doc) {
      console.log(
        `[DEBUG] Completed document ${doc.id} status in reactive ref:`,
        documentStatuses.value[doc.id]
      )
      console.log(
        `[DEBUG] Completed document ${doc.id} status in store after refresh:`,
        doc.status
      )
      // Double-check the status color
      const statusColor = getStatusColor(
        documentStatuses.value[doc.id] || doc.status,
        doc.brief_metadata
      )
      console.log(
        `[DEBUG] Status color for completed document ${doc.id}:`,
        statusColor
      )
    }
  }

  // Show consolidated toasts if needed
  if (completedDocs.length === 1) {
    toast({
      title: 'Processing Complete',
      description: `${completedDocs[0]} processing has completed successfully`,
      variant: 'default'
    })

    // Check document status after toast
    const doc = documentStore.documents.find(
      (doc) => doc.title === completedDocs[0]
    )
    if (doc) {
      console.log(`[DEBUG] Document ${doc.id} status after toast:`, doc.status)
    }
  } else if (completedDocs.length > 1) {
    toast({
      title: 'Processing Complete',
      description: `${completedDocs.length} documents have completed processing`,
      variant: 'default'
    })
  }

  if (failedDocs.length === 1) {
    toast({
      title: 'Processing Failed',
      description: `${failedDocs[0]} processing has failed`,
      variant: 'destructive'
    })
  } else if (failedDocs.length > 1) {
    toast({
      title: 'Processing Failed',
      description: `${failedDocs.length} documents have failed processing`,
      variant: 'destructive'
    })
  }

  if (processingDocumentIds.value.size === 0) {
    stopPolling()
  }
}

// Stop polling
const stopPolling = () => {
  console.log('stop')
  if (pollingInterval.value) {
    window.clearInterval(pollingInterval.value)
    pollingInterval.value = null
    processingDocumentIds.value.clear()
    console.log('[DEBUG] Stopped polling for document updates')
  }
}

// Clean up on component unmount
onUnmounted(() => {
  stopPolling()
})

// Initialize document statuses on mount
onMounted(async () => {
  await documentStore.fetchDocuments()

  // Initialize document statuses
  documentStore.documents.forEach((doc) => {
    documentStatuses.value[doc.id] = doc.status

    // Only add to processing queue if it's actually still processing
    if (doc.status === 'processing') {
      processingDocumentIds.value.add(doc.id)
    }
  })

  // Start polling if there are processing documents
  if (processingDocumentIds.value.size > 0) {
    startPolling()
  }
})

// Watch for changes in documents and refresh table
watch(
  () => documentStore.documents,
  (newDocs, oldDocs) => {
    console.log('[DEBUG] Documents changed, refreshing table')

    // Check if any document status has changed
    if (oldDocs) {
      for (let i = 0; i < newDocs.length; i++) {
        const newDoc = newDocs[i]
        console.log(oldDocs)
        console.log(newDoc)
        const oldDoc = oldDocs.find((doc) => doc.id === newDoc.id)
        console.log(oldDoc)
        if (oldDoc && oldDoc.status !== newDoc.status) {
          console.log(
            `[DEBUG] Document ${newDoc.id} status changed from ${oldDoc.status} to ${newDoc.status}`
          )
        }
      }
    }

    // Force table to refresh
    table.value.getRowModel()
    console.log('[DEBUG] Table refreshed after documents changed')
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
  completed_with_warnings: string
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
  console.log(`[DEBUG] Getting status color for status: ${status}`, metadata)

  // If there are errors in metadata, show as failed regardless of status
  if (metadata?.task_chain?.errors && metadata.task_chain.errors.length > 0) {
    console.log('[DEBUG] Found errors in task_chain, returning red')
    return 'bg-red-500'
  }

  const statusMap: StatusColorMap = {
    completed: 'bg-green-500',
    completed_with_warnings: 'bg-yellow-500',
    processing: 'bg-blue-500 animate-pulse',
    failed: 'bg-red-500',
    not_started: 'bg-gray-400'
  }

  const color = statusMap[status.toLowerCase()] || 'bg-gray-400'
  console.log(`[DEBUG] Status color for ${status}: ${color}`)
  return color
}

const getProcessingInfo = (doc: ApiDocument) => {
  // We only need to check for errors now
  if (doc.brief_metadata?.errors && doc.brief_metadata.errors.length > 0) {
    return {
      firstError: doc.brief_metadata.errors[0].error
    }
  }

  // Fall back to task_chain if available
  const taskChain = doc.brief_metadata?.task_chain
  if (taskChain?.errors && taskChain.errors.length > 0) {
    return {
      firstError: taskChain.errors[0].error
    }
  }

  return null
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
      // Use our reactive reference instead of row.getValue
      const status =
        documentStatuses.value[doc.id] || (row.getValue('status') as string)
      console.log(
        `[DEBUG] Rendering status cell for document ${
          doc.id
        }, status from reactive ref: ${status}, from row: ${row.getValue(
          'status'
        )}`
      )

      const statusColor = getStatusColor(status, doc.brief_metadata)
      const processingInfo = getProcessingInfo(doc)

      // Create a simple tooltip that just shows status or error
      const tooltip = processingInfo?.firstError
        ? `Error: ${processingInfo.firstError}`
        : status === 'processing'
        ? 'Processing document...'
        : getStatusLabel(status)

      // Use a single light indicator as requested
      return h(
        'div',
        {
          class: 'flex items-center justify-center',
          title: tooltip
        },
        [
          h('div', {
            class: `w-3 h-3 rounded-full ${
              status === 'processing' ? 'animate-pulse' : ''
            } ${statusColor}`
          })
        ]
      )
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
    header: () => h('div', { class: 'text-center color-text-muted' }, 'Author'),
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
      const url =
        (row.getValue('tracked_page_url') as string) ||
        row.original.brief_metadata?.target_url
      let displayUrl = 'Not set'

      if (url) {
        try {
          const parsedUrl = new URL(url)
          displayUrl =
            parsedUrl.pathname.replace(/^\//, '') || parsedUrl.hostname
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
                    () => [h(LucideTrash, { class: 'mr-2 h-4 w-4' }), 'Delete']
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
    },
    get globalFilter() {
      return globalFilter.value
    }
  }
}

const table = ref(useVueTable(tableOptions))

const onGlobalFilterChange = (value: string | number) => {
  if (typeof value === 'string') {
    globalFilter.value = value

    // Apply the filter to the table
    if (value) {
      const searchValue = value.toLowerCase()
      // Filter the documents based on the search value
      const filteredDocs = documentStore.documents.filter(
        (doc) =>
          doc.title.toLowerCase().includes(searchValue) ||
          (doc.description &&
            doc.description.toLowerCase().includes(searchValue)) ||
          (doc.focus_keyword &&
            doc.focus_keyword.toLowerCase().includes(searchValue)) ||
          (doc.url && doc.url.toLowerCase().includes(searchValue)) ||
          (doc.page_type && doc.page_type.toLowerCase().includes(searchValue))
      )

      // Update the table with filtered data
      table.value.setGlobalFilter(value)
    } else {
      // Reset to show all documents
      table.value.resetGlobalFilter()
    }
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
    console.log(`[DEBUG] Starting reprocessing for document ${document_id}`)
    const response = await api.reprocessDocument(document_id)
    console.log(`[DEBUG] Reprocess API response:`, response)

    if (response) {
      // Add document to the set of processing documents
      processingDocumentIds.value.add(document_id)
      console.log(
        `[DEBUG] Added document ${document_id} to processing queue:`,
        Array.from(processingDocumentIds.value)
      )

      // Start polling if not already polling
      startPolling()

      // Update the document status in the store to show it's processing
      updateDocumentStatus(document_id, 'processing')

      // Force table to refresh
      table.value.getRowModel()
      console.log(`[DEBUG] Forced table refresh after status update`)

      // Trigger the fetch but don't await it
      documentStore.fetchDocuments()

      toast({
        title: 'Processing Started',
        description: 'Document reprocessing has been initiated'
      })

      return true
    }
    return false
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

// Helper functions for status display
const getStatusVariant = (
  status: string
): 'default' | 'secondary' | 'destructive' | 'outline' => {
  const statusMap: Record<
    string,
    'default' | 'secondary' | 'destructive' | 'outline'
  > = {
    completed: 'default',
    processing: 'secondary',
    failed: 'destructive',
    not_started: 'outline'
  }
  return statusMap[status.toLowerCase()] || 'default'
}

const getStatusLabel = (status: string) => {
  const statusMap: Record<string, string> = {
    completed: 'Completed',
    processing: 'Processing',
    failed: 'Failed',
    not_started: 'Not Started'
  }
  return statusMap[status.toLowerCase()] || status
}

const documentCreated = (document_id: string) => {
  documentStatuses.value[document_id] = 'processing'
  setTimeout(() => {
    reprocessDocument(document_id)
  }, 2000) // 3000 milliseconds = 3 seconds
}
</script>

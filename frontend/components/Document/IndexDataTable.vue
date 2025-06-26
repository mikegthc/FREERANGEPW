<template>
  <div v-show="showTable">
    <div class="flex items-center justify-between py-4">
      <div class="flex gap-4">
        <Input
          class="min-w-64 max-w-md"
          placeholder="Search..."
          aria-label="Search documents"
          :model-value="globalFilter"
          @update:model-value="onGlobalFilterChange" />
        <Select
          aria-description="Team of the brief"
          :aria-describedby="undefined"
          @update:model-value="onTenantFilterChange"
          :modelValue="tenantID"
          v-if="
            documentStore.tenants.length > 1 ||
            (userCookie && userCookie.is_superuser === true)
          ">
          <SelectTrigger class="min-w-64 bg-white">
            <SelectValue placeholder="Select the team" />
          </SelectTrigger>
          <SelectContent>
            <SelectGroup>
              <SelectItem value="0">Any team</SelectItem>
              <SelectItem
                v-for="tenant in documentStore.tenants"
                :key="tenant.id"
                :value="tenant.id">
                {{ tenant.name }}
                ({{ tenant.domain }})
              </SelectItem>
            </SelectGroup>
          </SelectContent>
        </Select>
      </div>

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
                class="h-14 hover:bg-muted/50"
                :class="tableRowClass(row)"
                @click="tableRowClicked(row)">
                <template
                  v-for="cell in row.getVisibleCells()"
                  :key="cell.id">
                  <TableCell
                    :data-pinned="cell.column.getIsPinned()"
                    :colspan="
                      cell.column.id === 'title' &&
                      row.original.status === 'processing'
                        ? 3
                        : 1
                    "
                    v-if="
                      row.original.status === 'processing' &&
                      (cell.column.id === 'tracked_page_url' ||
                        cell.column.id === 'created_by_id')
                        ? false
                        : true
                    "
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
                </template>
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
  LucideCircle,
  Loader2Icon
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
import { Avatar, AvatarFallback } from '~/components/ui/avatar'
import { useApi } from '~/composables/useApi'
import { Progress } from '@/components/ui/progress'
import { Alert, AlertDescription, AlertTitle } from '~/components/ui/alert'
import DocumentIndexDataTableCellStatus from './IndexDataTable/Cell/Status.vue'
import DocumentIndexDataTableCellTitle from './IndexDataTable/Cell/Title.vue'
import DocumentIndexDataTableCellURL from './IndexDataTable/Cell/URL.vue'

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

const userCookie = useCookie<User>('app_user')
const TENANT_FILTER_KEY = 'tennant_filter'

const documentStore = useDocumentStore()
const { toast } = useToast()
const api = useApi()

// Add polling mechanism for document processing
const pollingInterval = ref<number | null>(null)
const processingDocumentIds = ref<Set<string>>(new Set())

// Add a reactive reference to track document statuses and progress
const documentStatuses = ref<Record<string, string>>({})
const documentProgress = ref<Record<string, number>>({})
const highestCompletedTasksCount = ref<Record<string, number>>({})

const showTable = ref(false)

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

// Helper function to update document status
const updateDocumentStatus = (
  docId: string,
  newStatus: string,
  progress: number = 0,
  taskInfo?: { currentTask: string; completedTasks: number; totalTasks: number }
) => {
  const docIndex = documentStore.documents.findIndex((doc) => doc.id == docId)
  if (docIndex !== -1) {
    console.log(
      `[DEBUG] Updating document ${docId} status from ${documentStore.documents[docIndex].status} to ${newStatus}`
    )
    // Create a new array reference to trigger reactivity
    if (newStatus === 'processing') {
      documentStore.documents[docIndex].status = newStatus
    } else {
      documentStore.documents = documentStore.documents.map((doc, index) =>
        index === docIndex ? { ...doc, status: newStatus } : doc
      )
    }

    // Also update our reactive references
    documentStatuses.value[docId] = newStatus
    documentProgress.value[docId] = progress
    if (taskInfo) {
      documentTasks.value[docId] = taskInfo
    }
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
  // Poll every 10 seconds to prevent excessive polling
  if (!pollingInterval.value) {
    pollingInterval.value = window.setInterval(pollDocumentUpdates, 10000)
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

  // Track completed documents to show a single toast at the end
  const completedDocs: string[] = []
  const failedDocs: string[] = []

  // Check each processing document individually using the processing-status endpoint
  const statusChecks = Array.from(processingDocumentIds.value).map(
    async (docId) => {
      try {
        const status = await api.getProcessingStatus(docId)

        if (!status) {
          console.log(`[DEBUG] No status returned for document ${docId}`)
          return
        }

        // Add detailed logging about the response
        console.log(`[DEBUG] Status response for document ${docId}:`, {
          status: status.status,
          progress: status.progress,
          current_task: status.current_task,
          task_count: status.tasks ? Object.keys(status.tasks).length : 0,
          core_tasks: status.tasks
            ? Object.keys(status.tasks).filter(
                (t: string) =>
                  !['attach_sections', 'page_performance'].includes(t)
              )
            : []
        })

        // If there are tasks present, log details about task status
        if (status.tasks && Object.keys(status.tasks).length > 0) {
          const taskDetails = Object.entries(status.tasks).map(
            ([name, info]: [string, any]) => {
              return {
                name,
                completed: info.completed || info.status === 'completed',
                status: info.status,
                is_core:
                  info.is_core_task !== false &&
                  !['attach_sections', 'page_performance'].includes(name)
              }
            }
          )
          console.log(`[DEBUG] Detailed task status for ${docId}:`, taskDetails)
        }

        // Verify that the response is for the correct document
        if (status.brief_id && status.brief_id.toString() !== docId) {
          console.log(
            `[DEBUG] Response brief_id ${status.brief_id} doesn't match requested document ${docId}`
          )
          return
        }

        // Find the document in the store
        const docIndex = documentStore.documents.findIndex(
          (doc) => doc.id.toString() === docId
        )
        if (docIndex === -1) {
          console.log(`[DEBUG] Document ${docId} not found in store`)
          return
        }

        const doc = documentStore.documents[docIndex]

        // Get comprehensive task information
        let currentTask = status.current_task || ''
        let completedTasks = 0
        let totalTasks = 1

        // Process task information from the response
        if (status.tasks) {
          // Count completed tasks properly
          completedTasks = 0
          // Filter to only count core tasks (excluding background tasks)
          const coreTaskNames = Object.keys(status.tasks).filter(
            (name) => !['attach_sections', 'page_performance'].includes(name)
          )

          for (const taskName of coreTaskNames) {
            const taskInfo = status.tasks[taskName]
            if (taskInfo.completed || taskInfo.status === 'completed') {
              completedTasks++
            }
          }

          // Check if we've seen a higher completed count for this document before
          // This prevents the count from going backward
          if (
            !highestCompletedTasksCount.value[docId] ||
            completedTasks > highestCompletedTasksCount.value[docId]
          ) {
            highestCompletedTasksCount.value[docId] = completedTasks
          } else {
            // Use the highest count we've seen so far to prevent going backward
            completedTasks = highestCompletedTasksCount.value[docId]
          }

          // If no current task is specified but we have tasks, find an in-progress task
          if (!currentTask) {
            for (const [taskName, taskInfo] of Object.entries(status.tasks)) {
              // Skip background tasks
              if (['attach_sections', 'page_performance'].includes(taskName)) {
                continue
              }

              if (
                taskInfo.status === 'running' ||
                (!taskInfo.completed &&
                  taskInfo.started_at &&
                  !taskInfo.completed_at)
              ) {
                currentTask = taskName
                break
              }
            }

            // If we still don't have a current task but some tasks aren't complete,
            // find the first non-completed task
            if (!currentTask && completedTasks < 7) {
              for (const [taskName, taskInfo] of Object.entries(status.tasks)) {
                if (
                  !['attach_sections', 'page_performance'].includes(taskName) &&
                  !taskInfo.completed &&
                  taskInfo.status !== 'completed'
                ) {
                  currentTask = taskName
                  break
                }
              }
            }
          }

          // Format task name for display (convert snake_case to Title Case)
          if (currentTask) {
            currentTask = currentTask
              .split('_')
              .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
              .join(' ')
          }
        }

        // Update task info calculation to consistently track core tasks
        const taskInfo = {
          currentTask,
          completedTasks,
          totalTasks: 7 // Always use 7 as total core tasks, matching backend core_tasks list
        }
        documentTasks.value[docId] = taskInfo

        // Special case: If progress is high (>90%) but task count is low, adjust task count
        if (status.progress >= 90 && completedTasks < 6) {
          documentTasks.value[docId].completedTasks = 6
          highestCompletedTasksCount.value[docId] = 6
          console.log(
            `[DEBUG] Adjusted task count to 6/7 because progress is high (${status.progress}%)`
          )
        }

        // Log consistent task counts
        console.log(
          `[DEBUG] Document ${docId} progress: ${status.progress}%, task: ${currentTask}, completed: ${completedTasks}/${taskInfo.totalTasks}`
        )

        // Pass updated task info in all status updates
        if (
          status.status === 'completed' ||
          status.status === 'completed_with_warnings'
        ) {
          // When status is completed, always show full task completion
          const completedTaskInfo = {
            currentTask: '',
            completedTasks: 7, // All tasks completed
            totalTasks: 7
          }

          // Update highest seen count
          highestCompletedTasksCount.value[docId] = 7

          updateDocumentStatus(
            docId,
            status.status,
            status.progress || 100,
            completedTaskInfo
          )
          processingDocumentIds.value.delete(docId)
          completedDocs.push(doc.title)
        } else if (status.status === 'failed') {
          updateDocumentStatus(docId, 'failed', 0, taskInfo)
          processingDocumentIds.value.delete(docId)
          failedDocs.push(doc.title)
        } else if (status.status === 'processing') {
          updateDocumentStatus(
            docId,
            'processing',
            status.progress || 0,
            taskInfo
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

  // Show consolidated toasts if needed
  if (completedDocs.length === 1) {
    toast({
      title: 'Processing Complete',
      description: `${completedDocs[0]} processing has completed successfully`,
      variant: 'default'
    })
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

const tenantID = ref('')

// Initialize document statuses on mount
onMounted(async () => {
  await documentStore.fetchTenants()

  const tenantLSValue = getTenantFilter()
  // Set the default tenant ID
  let defaultTenantId =
    documentStore.tenants.find((e) => e.selected === true)?.id ?? null
  if (tenantLSValue != null) {
    defaultTenantId = tenantLSValue === 0 ? null : tenantLSValue
  }
  tenantID.value = defaultTenantId ?? '0'

  // Update column visibility based on tenant count and superuser status
  columnVisibility.value = {
    ...columnVisibility.value,
    tenant_id:
      documentStore.tenants.length > 1 ||
      (userCookie && userCookie.is_superuser === true)
  }

  // Apply the tenant filter if a default tenant is selected and user has multiple tenants
  if (
    defaultTenantId &&
    (documentStore.tenants.length > 1 || userCookie.is_superuser === true)
  ) {
    // Need to wait for table to be initialized
    nextTick(() => {
      if (table.value) {
        console.log('Applying initial tenant filter:', defaultTenantId)
        applyCustomFilter([defaultTenantId], 'tenant_id')
      }
      showTable.value = true
    })
  } else {
    showTable.value = true
  }

  // Initialize document statuses
  documentStore.documents.forEach((doc) => {
    documentStatuses.value[doc.id] = doc.status

    // Initialize progress based on brief_metadata if available
    let progress = 0
    if (doc.brief_metadata) {
      // Use type casting to access potentially missing properties
      const metadata = doc.brief_metadata as any
      if (metadata.processing_progress) {
        progress = metadata.processing_progress
      }
    }
    documentProgress.value[doc.id] = progress

    // Initialize task information
    let currentTask = ''
    let completedTasks = 0
    const totalTasks = 7 // Always use 7 as the fixed core task count

    // If brief_metadata has task_chain data, use it to initialize tasks
    if (doc.brief_metadata) {
      // Use type casting to access potentially missing properties
      const metadata = doc.brief_metadata as any
      if (metadata.task_chain) {
        const taskChain = metadata.task_chain
        currentTask = taskChain.current_task || ''

        // Count completed tasks
        if (taskChain.tasks) {
          completedTasks = Object.values(taskChain.tasks).filter(
            (task: any) => task.completed
          ).length
        }
      }
    }

    // Initialize highest completed task count
    highestCompletedTasksCount.value[doc.id] = completedTasks

    // Store task information for display
    documentTasks.value[doc.id] = {
      currentTask,
      completedTasks,
      totalTasks
    }

    // Only add to processing queue if it's actually still processing
    if (doc.status === 'processing') {
      processingDocumentIds.value.add(doc.id.toString())
    }
  })

  // Start polling if there are processing documents
  if (processingDocumentIds.value.size > 0) {
    startPolling()
  }
})

const sorting = ref<SortingState>([])
// Initialize column visibility with tenant_id column hidden by default
const columnVisibility = ref<VisibilityState>({
  tenant_id:
    documentStore.tenants.length > 1 ||
    (userCookie && userCookie.is_superuser === true)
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

const columns: ColumnDef<ApiDocument>[] = [
  {
    accessorKey: 'status',
    header: () => h('div', { class: 'text-center color-text-muted' }, 'Status'),
    cell: ({ row }: { row: TableRow }) => {
      const doc = row.original
      const taskInfo = documentTasks.value[doc.id] || {
        currentTask: '',
        completedTasks: 0,
        totalTasks: 0
      }

      return h(DocumentIndexDataTableCellStatus, {
        status: row.getValue('status') || 'not_started',
        created_at: doc.created_at,
        processingProgress: documentProgress.value[doc.id] || 0,
        currentTask: taskInfo.currentTask,
        completedTasks: taskInfo.completedTasks,
        totalTasks: taskInfo.totalTasks
      })
    }
  },
  {
    accessorKey: 'title',
    header: () =>
      h('div', { class: 'text-left ps-4 color-text-muted' }, 'Title'),
    cell: ({ row }: { row: TableRow }) => {
      const doc = row.original
      if (!doc) return null

      // Get task info, with default values for new documents
      const taskInfo = documentTasks.value[doc.id] || {
        currentTask: doc.status === 'processing' ? 'initializing' : '',
        completedTasks: 0,
        totalTasks: 1
      }

      return h(DocumentIndexDataTableCellTitle, {
        doc,
        currentTask: taskInfo.currentTask,
        completedTasks: taskInfo.completedTasks,
        totalTasks: taskInfo.totalTasks
      })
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

      return h(DocumentIndexDataTableCellURL, {
        url: url
      })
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
    accessorKey: 'tenant_id',
    header: () => h('div', { class: 'text-left color-text-muted' }, 'Team'),
    cell: ({ row }: { row: TableRow }) => {
      const tenantId = row.getValue('tenant_id')
      return h(
        'div',
        {
          class: 'text-left text-sm color-text-muted'
        },
        getTenantName(tenantId)
      )
    },
    filterFn: (row, columnId, filterValue: number[]) => {
      if (filterValue.length === 0) {
        return true
      }
      const tenant_id = row.original.tenant_id
      return filterValue.includes(tenant_id)
    }
  },
  // {
  //   accessorKey: 'page_type',
  //   header: () => h('div', { class: 'text-left color-text-muted' }, 'Type'),
  //   cell: ({ row }: { row: TableRow }) => {
  //     const pageType = row.getValue('page_type')
  //     return h(
  //       'div',
  //       {
  //         class: 'text-left text-sm color-text-muted capitalize'
  //       },
  //       pageType || ''
  //     )
  //   }
  // },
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

const applyCustomFilter = (value: [], columnId: string) => {
  const filters = [...table.value.getState().columnFilters]
  const existingFilterIndex = filters.findIndex(
    (filter) => filter.id === columnId
  )

  if (existingFilterIndex > -1) {
    // Update existing filter
    filters[existingFilterIndex].value = value
  } else {
    // Add new filter
    filters.push({ id: columnId, value })
  }
  // Update table state with new filters
  columnFilters.value = filters
}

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

const onTenantFilterChange = (value: string | number) => {
  tenantID.value = value
  // Convert string to number if needed, since tenant_id is stored as a number
  const numericValue = typeof value === 'string' ? parseInt(value) : value
  localStorage.setItem(TENANT_FILTER_KEY, String(numericValue))
  // Apply filter only if a valid tenant is selected (not '0')
  applyCustomFilter(value === '0' ? [] : [numericValue], 'tenant_id')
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

const dialogDescription = computed(() => {
  if (!documentToDelete.value) return ''
  return `Are you sure you want to delete "${documentToDelete.value.title}"? This action cannot be undone.`
})

const reprocessDocument = async (document_id: string) => {
  try {
    console.log(`[DEBUG] Starting reprocessing for document ${document_id}`)
    const success = await documentStore.reprocessDocument(document_id)
    console.log(`[DEBUG] Reprocess success:`, success)

    if (success) {
      // Add only this document to the processing queue
      processingDocumentIds.value.clear() // Clear any existing processing documents
      processingDocumentIds.value.add(document_id)
      console.log(
        `[DEBUG] Added document ${document_id} to processing queue:`,
        Array.from(processingDocumentIds.value)
      )

      // Update only this document's status
      updateDocumentStatus(document_id, 'processing', 0)

      // Start polling if not already polling
      startPolling()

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

const documentCreated = async (document_id: string, tennant_id?: string) => {
  console.log(`[DEBUG] Document created with ID: ${document_id}`)

  // Change tenant filter state
  if (tennant_id != undefined && tennant_id != tenantID.value) {
    tenantID.value = '0'
    onTenantFilterChange('0')
  }

  // Initialize task information for the new document
  documentTasks.value[document_id] = {
    currentTask: 'initializing',
    completedTasks: 0,
    totalTasks: 1
  }
  documentStatuses.value[document_id] = 'processing'
  documentProgress.value[document_id] = 0

  // Add to processing queue
  processingDocumentIds.value.add(document_id)

  // Start polling immediately
  startPolling()

  // Automatically trigger processing for the new document
  try {
    console.log(
      `[DEBUG] Automatically triggering processing for new document ${document_id}`
    )
    const success = await documentStore.processDocument(document_id)
    if (success) {
      console.log(
        `[DEBUG] Processing successfully triggered for document ${document_id}`
      )
    } else {
      console.error(
        `[DEBUG] Failed to trigger processing for document ${document_id}`
      )
      toast({
        title: 'Warning',
        description:
          'Document created but processing could not be started automatically',
        variant: 'destructive'
      })
    }
  } catch (error) {
    console.error(
      `[DEBUG] Error triggering processing for document ${document_id}:`,
      error
    )
    toast({
      title: 'Error',
      description:
        'Document created but an error occurred when starting processing',
      variant: 'destructive'
    })
  }
}

const tableRowClicked = (row: Row<ApiDocument>) => {
  if (row.original.status === 'completed') {
    navigateTo(`/documents/${row.original.id.toString()}`)
  } else {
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

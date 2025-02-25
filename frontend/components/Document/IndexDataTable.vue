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

    <!-- Processing Queue Overview -->
    <div v-if="processingDocumentIds.size > 0" class="mb-4">
      <div class="rounded-md border p-4 bg-muted/20">
        <div class="flex justify-between items-center mb-2">
          <div class="flex items-center gap-2">
            <LucideLoader2 class="h-4 w-4 text-primary animate-spin" />
            <h3 class="text-sm font-medium">Processing Queue</h3>
          </div>
          <Badge>{{ processingDocumentIds.size }} Document(s)</Badge>
        </div>
        <div class="space-y-2">
          <div 
            v-for="docId in Array.from(processingDocumentIds)" 
            :key="docId" 
            class="flex items-center justify-between p-2 rounded-md hover:bg-muted/50 cursor-pointer"
            @click="showProcessingDetailsForDoc(docId)">
            <div class="flex items-center gap-2">
              <div class="w-2 h-2 rounded-full bg-blue-500 animate-pulse"></div>
              <span class="text-sm truncate max-w-[200px]">
                {{ getDocumentTitle(docId) }}
              </span>
            </div>
            <div class="flex items-center gap-3">
              <span class="text-xs text-muted-foreground whitespace-nowrap max-w-[200px] truncate">
                {{ getDocumentStepDescription(docId) }}
              </span>
              <span class="text-xs text-muted-foreground min-w-[30px] text-right">
                {{ getDocumentProgress(docId) }}%
              </span>
              <Progress class="w-16 h-1.5" :value="getDocumentProgress(docId)" />
            </div>
          </div>
        </div>
      </div>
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
                  row.original.status === 'processing' ? 'bg-blue-50/50 dark:bg-blue-950/10' : '',
                  row.original.status === 'failed' ? 'border-l-4 border-red-700' : 
                  row.original.status === 'completed' ? 'border-l-4 ' : ''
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

  <!-- Processing Details Dialog -->
  <Dialog
    :open="showProcessingDetails"
    @update:open="showProcessingDetails = false">
    <DialogContent class="sm:max-w-md">
      <DialogHeader>
        <DialogTitle>Processing Document</DialogTitle>
        <DialogDescription>
          {{ currentProcessingDoc?.title || 'Document' }} is being processed
        </DialogDescription>
      </DialogHeader>
      
      <div class="space-y-4 py-4">
        <!-- Overall progress indicator -->
        <div class="mb-4">
          <div class="flex justify-between items-center mb-2">
            <span class="text-sm font-medium">Overall Progress</span>
            <span class="text-sm text-muted-foreground">{{ getOverallProgress() }}%</span>
          </div>
          <Progress :value="getOverallProgress()" class="h-2" />
        </div>
        
        <!-- Processing steps with status indicators -->
        <div class="space-y-3">
          <div v-for="(step, index) in processingSteps" :key="index" 
               class="flex items-center gap-3 p-2 rounded-md" 
               :class="getStepClass(step, currentProcessingDoc)">
            <div class="flex-shrink-0">
              <div v-if="step.completed" class="h-8 w-8 rounded-full bg-green-100 flex items-center justify-center">
                <LucideCheckCircle2 class="h-5 w-5 text-green-600" />
              </div>
              <div v-else-if="step.active" class="h-8 w-8 rounded-full bg-blue-100 flex items-center justify-center">
                <LucideLoader2 class="h-5 w-5 text-blue-600 animate-spin" />
              </div>
              <div v-else class="h-8 w-8 rounded-full bg-muted flex items-center justify-center">
                <span class="text-sm font-medium">{{ index + 1 }}</span>
              </div>
            </div>
            <div class="flex-1">
              <h4 class="text-sm font-medium">{{ step.name }}</h4>
              <p class="text-xs text-muted-foreground">{{ getStepDescriptionText(step) }}</p>
            </div>
            <div v-if="step.active">
              <Progress :value="getStepProgress(step, currentProcessingDoc)" class="w-16 h-2" />
            </div>
          </div>
        </div>
        
        <!-- Current activity details when available -->
        <div v-if="getCurrentActivityDetails()" class="mt-4 p-3 rounded-md border bg-accent/10">
          <h4 class="text-sm font-medium mb-1">Current Activity</h4>
          <p class="text-sm">{{ getCurrentActivityDetails() }}</p>
        </div>
        
        <!-- Estimated time remaining -->
        <div v-if="getEstimatedTimeRemaining()" class="flex justify-between items-center text-sm mt-4">
          <span class="text-muted-foreground">Estimated time remaining:</span>
          <span class="font-medium">{{ getEstimatedTimeRemaining() }}</span>
        </div>
        
        <!-- Errors section if any -->
        <div v-if="processingErrors.length > 0" class="mt-4">
          <Alert variant="destructive">
            <AlertTitle>Processing Errors</AlertTitle>
            <AlertDescription>
              <ul class="list-disc pl-4 space-y-1 text-sm">
                <li v-for="(error, i) in processingErrors" :key="i">
                  {{ error.task }}: {{ error.error }}
                </li>
              </ul>
            </AlertDescription>
          </Alert>
        </div>
      </div>
      
      <DialogFooter>
        <Button v-if="processingErrors.length > 0" 
                @click="currentProcessingDoc && currentProcessingDoc.id ? reprocessDocument(currentProcessingDoc.id) : null" 
                variant="default">
          <LucideRotateCw class="h-4 w-4 mr-2" />
          Retry Processing
        </Button>
        <Button @click="showProcessingDetails = false" variant="outline">
          Close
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
  progress: number;
  current_task: string | null;
  errors: Array<{task: string, error: string, timestamp: string}>;
  started_at?: string;
  updated_at?: string;
  tasks?: Record<string, boolean>;
  task_details?: {
    main_task: string;
    description: string;
    sub_step: string;
    sub_progress: number;
    updated_at: string;
  };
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

// Add polling mechanism for document processing
const pollingInterval = ref<number | null>(null)
const processingDocumentIds = ref<Set<string>>(new Set())

// Start polling for document updates
const startPolling = () => {
  // Poll every 3 seconds
  if (!pollingInterval.value) {
    pollingInterval.value = window.setInterval(pollDocumentUpdates, 3000)
    console.log('[DEBUG] Started polling for document updates')
  }
}

// Poll for document updates
const pollDocumentUpdates = async () => {
  if (processingDocumentIds.value.size === 0) {
    stopPolling()
    return
  }
  
  console.log('[DEBUG] Polling for document updates, tracking:', Array.from(processingDocumentIds.value))
  
  // Fetch latest documents data
  await documentStore.fetchDocuments()
  
  // Track completed documents to show a single toast at the end
  const completedDocs: string[] = []
  const failedDocs: string[] = []
  
  // Check for documents that have completed or failed
  documentStore.documents.forEach(doc => {
    if (processingDocumentIds.value.has(doc.id)) {
      // Get processing info to check progress
      const processingInfo = getProcessingInfo(doc)
      const progress = processingInfo?.progress || 0
      const currentTask = processingInfo?.currentTask || ''
      
      // Check if document is completed or failed
      const isCompleted = 
        doc.status === 'completed' || 
        progress >= 100 || 
        currentTask === 'completed' || 
        processingInfo?.currentTask === 'completed';
      
      const isFailed = doc.status === 'failed';
      
      // If document is completed or failed, remove from processing queue
      if (isCompleted || isFailed || doc.status !== 'processing') {
        // Remove from processing queue
        processingDocumentIds.value.delete(doc.id)
        
        // Add to appropriate list for toast notification
        if (isFailed) {
          failedDocs.push(doc.title)
        } else if (isCompleted) {
          completedDocs.push(doc.title)
        }
      }
    }
  })
  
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

// Fetch documents when component mounts
onMounted(async () => {
  await documentStore.fetchDocuments()
  
  // Check for any documents that are already processing
  documentStore.documents.forEach(doc => {
    // Get processing info to check progress and status
    const processingInfo = getProcessingInfo(doc)
    const progress = processingInfo?.progress || 0
    const currentTask = processingInfo?.currentTask || ''
    
    // Only add to processing queue if it's actually still processing
    // (status is processing AND progress is less than 100% AND current task is not "completed")
    if (doc.status === 'processing' && 
        progress < 100 && 
        currentTask !== 'completed') {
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
  // If there are errors in metadata, show as failed regardless of status
  if (metadata?.task_chain?.errors && metadata.task_chain.errors.length > 0) {
    return 'bg-red-500'
  }

  const statusMap: StatusColorMap = {
    completed: 'bg-green-500',
    completed_with_warnings: 'bg-yellow-500',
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

  // Get task details from brief_metadata if available
  const taskDetails = taskChain.task_details || {} as {
    main_task: string;
    description: string;
    sub_step: string;
    sub_progress: number;
    updated_at: string;
  };
  let stepDescription = ''
  
  // Use the detailed description from task_details if available
  if (taskDetails.description) {
    stepDescription = taskDetails.description
  } else {
    // Map the current task to our progress steps
    const currentTaskId = taskChain.current_task || ''
    const matchingStep = processingSteps.find(step => 
      currentTaskId.includes(step.taskIdentifier)
    )
    
    if (matchingStep) {
      stepDescription = matchingStep.description
      
      // Add sub-step description if we can identify it
      if (taskDetails.sub_step) {
        const subStepKey = taskDetails.sub_step
        // For each step, check if we have specific substep descriptions
        switch (matchingStep.taskIdentifier) {
          case 'serp_search':
            if (subStepKey === 'query') stepDescription = 'Preparing search query'
            else if (subStepKey === 'request') stepDescription = 'Searching for competitors'
            else if (subStepKey === 'parse') stepDescription = 'Processing search results'
            break
          case 'competitor_scraping':
            if (subStepKey === 'fetch') stepDescription = 'Downloading competitor content'
            else if (subStepKey === 'parse') stepDescription = 'Analyzing competitor content'
            break
          // Add more specific substep descriptions for other tasks
        }
      }
    }
  }
  
  // Calculate progress based on task chain and matching step
  let calculatedProgress = taskChain.progress || 0
  
  // If we have a specific sub-progress, use it within the task's range
  if (taskDetails.sub_progress !== undefined) {
    // Map the task-specific progress (0-100) to the overall progress
    const matchingStep = processingSteps.find(step => 
      (taskChain.current_task || '').includes(step.taskIdentifier)
    )
    
    if (matchingStep) {
      const [min, max] = matchingStep.progressRange
      calculatedProgress = min + ((max - min) * (taskDetails.sub_progress / 100))
    }
  }

  return {
    progress: Math.round(calculatedProgress),
    currentTask: taskChain.current_task || '',
    stepDescription: stepDescription,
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
      
      // Create a more informative tooltip
      const tooltip = processingInfo?.hasErrors && processingInfo.firstError
        ? `Error: ${processingInfo.firstError}`
        : processingInfo?.currentTask
          ? `${processingInfo?.stepDescription || ''} (${processingInfo.progress}%)`
          : getStatusLabel(status)

      // Use a single light indicator as requested
      return h('div', { 
        class: 'flex items-center justify-center',
        title: tooltip
      }, [
        h('div', {
          class: `w-3 h-3 rounded-full ${status === 'processing' ? 'animate-pulse' : ''} ${statusColor}`
        }),
        // Only show a tiny progress indicator for processing status
        status === 'processing' && processingInfo && h('div', { class: 'ml-2 text-xs text-muted-foreground' }, 
          `${processingInfo.progress}%`
        )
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
      const filteredDocs = documentStore.documents.filter(doc => 
        doc.title.toLowerCase().includes(searchValue) ||
        (doc.description && doc.description.toLowerCase().includes(searchValue)) ||
        (doc.focus_keyword && doc.focus_keyword.toLowerCase().includes(searchValue)) ||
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
    // Try to use the global processManager if available
    if (window && (window as any).processManager) {
      const success = await api.reprocessDocument(document_id)
      if (success) {
        // Add document to the set of processing documents
        processingDocumentIds.value.add(document_id)
        
        // Start polling if not already polling
        startPolling()
        
        // Just trigger the fetch but don't await it or treat it as callable
        documentStore.fetchDocuments()
        
        // Use the global processManager to show the processing UI
        ;(window as any).processManager.trackDocumentProcessing(document_id)
        
        toast({
          title: 'Processing Started',
          description: 'Document reprocessing has been initiated',
        })
        
        return true
      }
      return false
    } else {
      // Fall back to the old behavior if processManager is not available
      const response = await api.reprocessDocument(document_id)
      if (response) {
        // Add document to the set of processing documents
        processingDocumentIds.value.add(document_id)
        
        // Start polling if not already polling
        startPolling()
        
        // Just trigger the fetch but don't await it or treat it as callable
        documentStore.fetchDocuments()
        
        toast({
          title: 'Processing Started',
          description: 'Document reprocessing has been initiated',
        })
        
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

// Helper functions for status display
const getStatusVariant = (status: string): "default" | "secondary" | "destructive" | "outline" => {
  const statusMap: Record<string, "default" | "secondary" | "destructive" | "outline"> = {
    completed: "default",
    processing: "secondary",
    failed: "destructive",
    not_started: "outline"
  }
  return statusMap[status.toLowerCase()] || "default"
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

// Format relative time
const formatTimeAgo = (timestamp?: string) => {
  if (!timestamp) return ''
  
  const date = new Date(timestamp)
  const now = new Date()
  const diffInSeconds = Math.floor((now.getTime() - date.getTime()) / 1000)
  
  if (diffInSeconds < 60) return 'just now'
  if (diffInSeconds < 3600) return `${Math.floor(diffInSeconds / 60)} minutes ago`
  if (diffInSeconds < 86400) return `${Math.floor(diffInSeconds / 3600)} hours ago`
  return `${Math.floor(diffInSeconds / 86400)} days ago`
}

// Helper to get document title by ID
const getDocumentTitle = (docId: string) => {
  const doc = documentStore.documents.find(d => d.id === docId)
  return doc ? doc.title : 'Document'
}

// Helper to get document progress by ID
const getDocumentProgress = (docId: string) => {
  const doc = documentStore.documents.find(d => d.id === docId)
  if (!doc) return 0
  
  const processingInfo = getProcessingInfo(doc)
  return processingInfo?.progress || 0
}

// Processing Details Dialog
const showProcessingDetails = ref(false)
const currentProcessingDoc = ref<ApiDocument | null>(null)

// Define processing steps based on backend task chain
const processingSteps = [
  { 
    name: 'Initialization', 
    description: 'Starting document processing',
    taskIdentifier: 'initializing',
    progressRange: [0, 5],
    completed: false,
    active: false
  },
  { 
    name: 'Tracked Pages', 
    description: 'Processing tracked pages and content',
    taskIdentifier: 'tracked_pages',
    progressRange: [5, 20],
    completed: false,
    active: false
  },
  { 
    name: 'SERP Analysis', 
    description: 'Searching for competitors in search results',
    taskIdentifier: 'serp_search',
    progressRange: [20, 40],
    completed: false,
    active: false
  },
  { 
    name: 'Competitor Scraping', 
    description: 'Scraping competitor content',
    taskIdentifier: 'competitor_scraping',
    progressRange: [40, 60],
    completed: false,
    active: false
  },
  { 
    name: 'Content Analysis', 
    description: 'Analyzing content and extracting insights',
    taskIdentifier: 'content_analysis',
    progressRange: [60, 80],
    completed: false,
    active: false
  },
  { 
    name: 'Keyword Extraction', 
    description: 'Extracting and analyzing keywords',
    taskIdentifier: 'keyword_extraction',
    progressRange: [80, 100],
    completed: false,
    active: false
  }
]

// Computed property for processing errors
const processingErrors = computed(() => {
  if (!currentProcessingDoc.value) return []
  
  return currentProcessingDoc.value.brief_metadata?.errors || 
         currentProcessingDoc.value.brief_metadata?.task_chain?.errors || []
})

// Show processing details for a document
const showProcessingDetailsForDoc = (docId: string) => {
  const doc = documentStore.documents.find(d => d.id === docId)
  if (doc) {
    currentProcessingDoc.value = doc
    showProcessingDetails.value = true
  }
}

// Determine if a step is active or completed
const getStepClass = (step: any, doc: ApiDocument | null) => {
  if (!doc) return ''
  
  const progress = doc.brief_metadata?.processing_progress || 
                  doc.brief_metadata?.task_chain?.progress || 0
  const currentTask = doc.brief_metadata?.current_task || 
                     doc.brief_metadata?.task_chain?.current_task || ''
  
  // Set active/completed states based on progress
  step.active = (progress >= step.progressRange[0] && progress < step.progressRange[1]) ||
                currentTask.includes(step.taskIdentifier)
  step.completed = progress >= step.progressRange[1]
  
  return step.active ? 'bg-blue-50 dark:bg-blue-900/10' : 
         step.completed ? 'bg-green-50 dark:bg-green-900/10' : ''
}

// Get progress percentage for a specific step
const getStepProgress = (step: any, doc: ApiDocument | null) => {
  if (!doc) return 0
  
  const progress = doc.brief_metadata?.processing_progress || 
                  doc.brief_metadata?.task_chain?.progress || 0
  
  if (progress < step.progressRange[0]) return 0
  if (progress >= step.progressRange[1]) return 100
  
  // Calculate relative progress within this step
  const stepRange = step.progressRange[1] - step.progressRange[0]
  const stepProgress = progress - step.progressRange[0]
  return (stepProgress / stepRange) * 100
}

// Helper to get document step description by ID
const getDocumentStepDescription = (docId: string) => {
  const doc = documentStore.documents.find(d => d.id === docId)
  if (!doc) return ''
  
  const processingInfo = getProcessingInfo(doc)
  return processingInfo?.stepDescription || ''
}

// Helper to get overall progress
const getOverallProgress = () => {
  if (!currentProcessingDoc.value) return 0
  
  const progress = currentProcessingDoc.value.brief_metadata?.processing_progress || 
                    currentProcessingDoc.value.brief_metadata?.task_chain?.progress || 0
  return Math.round(progress)
}

// Helper to get step description text
const getStepDescriptionText = (step: any) => {
  if (!step) return ''
  return step.description
}

// Helper to get current activity details
const getCurrentActivityDetails = () => {
  if (!currentProcessingDoc.value) return ''
  
  const processingInfo = getProcessingInfo(currentProcessingDoc.value)
  return processingInfo?.stepDescription || ''
}

// Helper to get estimated time remaining
const getEstimatedTimeRemaining = () => {
  if (!currentProcessingDoc.value) return ''
  
  const processingInfo = getProcessingInfo(currentProcessingDoc.value)
  if (!processingInfo || !processingInfo.currentTask) return ''
  
  const now = new Date()
  const currentTaskDate = new Date(processingInfo.currentTask)
  const remainingTime = currentTaskDate.getTime() - now.getTime()
  
  if (remainingTime <= 0) return 'Completed'
  
  const diffInSeconds = Math.floor(remainingTime / 1000)
  if (diffInSeconds < 60) return 'just now'
  if (diffInSeconds < 3600) return `${Math.floor(diffInSeconds / 60)} minutes`
  if (diffInSeconds < 86400) return `${Math.floor(diffInSeconds / 3600)} hours`
  return `${Math.floor(diffInSeconds / 86400)} days`
}
</script>

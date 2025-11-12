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
            <TableRow v-if="store.isLoading">
              <TableCell :colspan="mode === 'seo_brief' ? 7 : 6">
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
                      :progress="documentProgress[row.original.id] || 0"
                      :currentTask="
                        documentTasks[row.original.id]?.currentTask || ''
                      "
                      :taskInfo="documentTasks[row.original.id]"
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
      </div>
      <div class="flex items-center justify-between space-x-2 py-4">
        <div class="flex items-center justify-end space-x-2 py-4">
          {{ pagination.pageIndex + 1 }}-{{ pagination.pageSize }} of
          {{ selectedStore.paginationStatus.total }}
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
  LucideCopy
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
        index === docIndex
          ? { ...doc, status: newStatus === 'completed' ? 'draft' : newStatus }
          : doc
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
        } else if (
          status.status === 'processing' ||
          status.status === 'running'
        ) {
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
  stopPolling()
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

    // Update column visibility based on tenant count and superuser status
    columnVisibility.value = {
      ...columnVisibility.value,
      tenant_id:
        documentStore.tenants.length > 1 ||
        (userData.value && userData.value.is_superuser === true)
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

const tableOptions: TableOptions<ApiDocument> = {
  get data() {
    return mode.value === 'seo_brief'
      ? documentStore.documents
      : contentsStore.contentDocuments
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

const table = ref(useVueTable(tableOptions))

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
  console.log(value)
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

const contentDocumentCreated = async (payload: {
  document_id: string
  brief_id: string
}) => {
  const { document_id } = payload
  console.log(`[DEBUG] Content document created with ID: ${document_id}`)

  // Initialize fake processing for content optimizer
  documentTasks.value[document_id] = {
    currentTask: 'Initializing',
    completedTasks: 0,
    totalTasks: 5 // Shorter processing for content optimizer
  }
  documentStatuses.value[document_id] = 'processing'
  documentProgress.value[document_id] = 0

  // Add to processing queue
  processingDocumentIds.value.add(document_id)

  // Start fake processing simulation
  startFakeProcessing(document_id)
}

// Fake processing simulation for content optimizer
const startFakeProcessing = (documentId: string) => {
  const fakeTasks = [
    { name: 'Initializing', progress: 0, duration: 1000 },
    { name: 'Loading Content', progress: 20, duration: 1000 },
    { name: 'Analyzing Structure', progress: 40, duration: 1000 },
    { name: 'Generating Suggestions', progress: 70, duration: 1000 },
    { name: 'Finalizing', progress: 100, duration: 1000 }
  ]

  let currentTaskIndex = 0

  const updateProgress = () => {
    if (currentTaskIndex < fakeTasks.length) {
      const task = fakeTasks[currentTaskIndex]

      // Update progress and task info
      documentProgress.value[documentId] = task.progress
      documentTasks.value[documentId] = {
        currentTask: task.name,
        completedTasks: currentTaskIndex,
        totalTasks: fakeTasks.length
      }

      // Update document status in store
      const docIndex = contentsStore.contentDocuments.findIndex(
        (doc) => doc.id.toString() === documentId
      )
      if (docIndex !== -1) {
        contentsStore.contentDocuments[docIndex].status = 'processing'
      }

      currentTaskIndex++

      if (currentTaskIndex < fakeTasks.length) {
        // Continue to next task
        setTimeout(updateProgress, task.duration)
      } else {
        // Processing complete
        setTimeout(() => {
          documentStatuses.value[documentId] = 'completed'
          documentProgress.value[documentId] = 100
          documentTasks.value[documentId] = {
            currentTask: '',
            completedTasks: fakeTasks.length,
            totalTasks: fakeTasks.length
          }

          // Update document status in store
          if (docIndex !== -1) {
            contentsStore.contentDocuments[docIndex].status = 'completed'
          }

          // Remove from processing queue
          processingDocumentIds.value.delete(documentId)

          // Refresh the documents list
          contentsStore.fetchContentDocuments({
            filters: getCurrentFilters()
          })

          toast({
            title: 'Processing Complete',
            description: 'Content optimization has completed successfully',
            variant: 'default'
          })
        }, task.duration)
      }
    }
  }

  // Start the fake processing
  updateProgress()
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

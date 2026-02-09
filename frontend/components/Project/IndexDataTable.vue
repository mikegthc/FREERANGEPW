<template>
  <div v-if="projectStore.projectsFetched">
    <div>
      <div class="flex items-center justify-between py-4">
        <div class="flex gap-4">
          <Input
            class="min-w-64 max-w-md"
            placeholder="Search..."
            aria-label="Search projects"
            v-model="searchQuery"
            @update:model-value="onGlobalFilterChange" />
        </div>
      </div>

      <div class="rounded-md border">
        <Table class="color-bg rounded-lg shadow-sm text-sm">
          <TableHeader>
            <TableRow class="h-10">
              <TableHead
                class="text-foreground px-4 whitespace-nowrap w-12"
                aria-hidden="true"
                aria-label="Project"></TableHead>
              <TableHead class="h-10 px-4 text-muted-foreground">
                Name
              </TableHead>
              <TableHead
                class="w-20 text-foreground h-10 px-4"
                aria-label="SEO Brief"></TableHead>
              <TableHead
                class="w-20 text-foreground h-10 px-4"
                aria-label="Content Optimization"></TableHead>
              <TableHead
                class="w-12 text-foreground h-10 px-4"
                aria-label="Actions"></TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow
              v-if="projectStore.isLoading && !projectStore.projectsFetched">
              <TableCell :colspan="5">
                <div class="flex items-center space-x-4 p-4">
                  <Skeleton class="h-12 w-12" />
                  {{ projectStore.isLoading }}
                  {{ projectStore.projectsFetched }}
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
                :key="row.original.id">
                <TableRow
                  :data-state="row.getIsSelected() && 'selected'"
                  class="h-14 hover:bg-muted/50 cursor-pointer"
                  @click="tableRowClicked(row, $event)">
                  <TableCell
                    class="text-foreground px-4 whitespace-nowrap w-12">
                    <LucideFolder class="w-5 h-5 text-muted-foreground" />
                  </TableCell>
                  <TableCell class="p-4">
                    <span class="text-foreground font-medium">
                      {{ row.original.title }}
                    </span>
                  </TableCell>
                  <TableCell
                    class="text-foreground px-4 whitespace-nowrap w-12">
                    <ProjectIndexDataTableCellElements
                      :elements="row.original.document_histogram"
                      :project-id="row.original.id"
                      type="brief" />
                  </TableCell>
                  <TableCell>
                    <ProjectIndexDataTableCellElements
                      :elements="row.original.document_histogram"
                      :project-id="row.original.id"
                      type="content_optimization" />
                  </TableCell>

                  <TableCell class="w-10">
                    <DropdownMenu>
                      <DropdownMenuTrigger
                        as-child
                        @click.stop>
                        <button
                          class="p-1 hover:bg-muted rounded-md cursor-pointer"
                          @click.stop
                          aria-label="Actions">
                          <LucideMoreHorizontal class="w-4 h-4" />
                        </button>
                      </DropdownMenuTrigger>
                      <DropdownMenuContent>
                        <DropdownMenuItem
                          @click="renameProject(row.original)"
                          class="cursor-pointer">
                          <LucideFileEdit class="mr-2 h-4 w-4" />
                          Rename
                        </DropdownMenuItem>
                        <DropdownMenuItem
                          @click="projectToDelete = row.original"
                          class="text-red-600 cursor-pointer">
                          <LucideTrash class="mr-2 h-4 w-4" />
                          Delete
                        </DropdownMenuItem>
                      </DropdownMenuContent>
                    </DropdownMenu>
                  </TableCell>
                </TableRow>
              </template>
            </template>

            <TableRow v-if="!table.getRowModel().rows?.length">
              <TableCell
                :colspan="5"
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
                projectStore.paginationStatus.total / pagination.pageSize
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

  <ProjectDocumentListSheet
    :project="projectToDisplaySheet"
    @close="projectToDisplaySheet = null" />

  <Dialog
    :open="!!projectToDelete"
    @update:open="projectToDelete = null">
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
          @click="projectToDelete = null">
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
  LucideChevronLast,
  LucideFileChartColumn,
  LucideFilePen,
  LucideExternalLink,
  LucideFolder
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

import { useToast } from '~/components/ui/toast'
import { Avatar, AvatarFallback } from '~/components/ui/avatar'
import Button from '../ui/button/Button.vue'
import { getInitials, formatRelativeTime } from '~/utils'
import { useProjectsStore } from '~/store/projects'

const { toast } = useToast()

const projectStore = useProjectsStore()

const emit = defineEmits<{
  (e: 'rename', project: Project): void
}>()

const filteredLanguage = ref('')
const filteredStatus = ref('')
const searchQuery = ref('')

const projectToDelete = ref<Project | null>(null)
const projectToDisplaySheet = ref<Project | null>(null)

// Helper function to get current filter state
const getCurrentFilters = () => {
  const filters: Record<string, any> = {}

  // Add search filter if present
  if (searchQuery.value && searchQuery.value !== '') {
    filters.search = searchQuery.value
  }
  return filters
}

// Initialize document statuses on mount
onMounted(async () => {
  // Initialize search query from store state
  const currentFilters = projectStore.projectsFilterParameters
    .filters as Record<string, any>
  if (currentFilters.search) {
    searchQuery.value = String(currentFilters.search)
  }

  await projectStore.fetchProjects({
    filters: getCurrentFilters()
  })
})

const pagination = ref<PaginationState>({
  pageIndex: 0,
  pageSize: 15
})

// Create a computed property for table data to ensure reactivity
// Return a new array reference to ensure Vue detects changes
const tableData = computed(() => {
  return [...projectStore.projects] as Project[]
})

const tableOptions: TableOptions<Project> = {
  get data() {
    return tableData.value
  },
  columns: [], // Empty columns array since we're using manual rendering
  manualPagination: true,
  get pageCount() {
    return Math.ceil(
      projectStore.paginationStatus.total / pagination.value.pageSize
    )
  },
  getCoreRowModel: getCoreRowModel(),

  onPaginationChange: (updater) => {
    const newPagination =
      typeof updater === 'function' ? updater(pagination.value) : updater
    pagination.value = newPagination

    projectStore.fetchProjects({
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

const table = useVueTable(tableOptions)

const onGlobalFilterChange = (value: string | number) => {
  // Update local search query state
  searchQuery.value = String(value)

  const filters = projectStore.projectsFilterParameters.filters as Record<
    string,
    any
  >

  if (value === '') {
    delete filters['search']
  } else {
    filters['search'] = value
  }

  projectStore.fetchProjects({
    filters: filters
  })
}

const onFilterChange = (value: string | number, key: string) => {
  const filters = projectStore.projectsFilterParameters.filters as Record<
    string,
    any
  >

  if (value === '' || value === '0') {
    delete filters[key]
  } else {
    filters[key] = value
  }

  projectStore.fetchProjects({
    filters: filters
  })
}

const confirmDelete = async () => {
  if (!projectToDelete.value?.id) return

  try {
    let success
    success = await projectStore.deleteProject(projectToDelete.value.id)
    if (success) {
      await projectStore.fetchProjects()
      toast({
        title: 'Success',
        description: 'Document deleted successfully'
      })
      projectToDelete.value = null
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
  if (!projectToDelete.value) return ''
  return `Are you sure you want to delete "${projectToDelete.value.title}"? This action cannot be undone.`
})

const renameProject = (project: Project) => {
  emit('rename', project)
}

const tableRowClicked = (row: Row<Project>, event?: Event) => {
  projectToDisplaySheet.value = row.original
}
</script>

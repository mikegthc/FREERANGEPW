<template>
  <div v-if="table">
    <div class="flex gap-4">
      <!-- Score Calculator -->
      <div
        class="w-72 flex-shrink-0 flex-grow-0"
        v-if="advancedMode">
        <div class="border rounded-lg bg-background/50 p-4">
          <h4 class="font-semibold mb-2">Score Settings</h4>
          <p class="text-xs color-text-muted">
            Use the sliders to assign scores based on your preferences or
            evaluation criteria. Adjust the values to reflect your rating, and
            labels below will help guide your selection
          </p>
          <DocumentDataTableScoreSliders
            :scoring="scoring"
            @scoreSlidersChange="scoreSlidersChange($event)"
            @scoreValuesSave="scoreValuesSave($event)" />
        </div>
      </div>

      <div class="flex-1">
        <!-- Filters -->
        <div v-if="advancedMode">
          <div class="flex gap-2 items-center py-2">
            <div class="flex gap-6 w-full justify-between">
              <div class="flex gap-3 w-full">
                <div class="flex gap-6">
                  <div class="relative w-64 max-w-sm items-center">
                    <Input
                      class="max-w-sm pl-10"
                      placeholder="Search..."
                      :model-value="table.getColumn('keyword')?.getFilterValue() as string"
                      @update:model-value="
                        table.getColumn('keyword')?.setFilterValue($event)
                      " />
                    <span
                      class="absolute start-0 inset-y-0 flex items-center justify-center px-2">
                      <LucideSearch
                        :stroke-width="1"
                        class="size-6 text-muted-foreground" />
                    </span>
                  </div>
                  <div class="relative min-w-32 max-w-sm items-center">
                    <DocumentDataTableFilterScore
                      @applyFilter="applyCustomFilter($event, 'score')" />
                  </div>
                  <div class="relative min-w-32 max-w-sm items-center">
                    <DocumentDataTableFilterIntent
                      @applyFilter="applyCustomFilter($event, 'intents')" />
                  </div>
                  <div class="relative min-w-32 max-w-sm items-center">
                    <DocumentDataTableFilterKD
                      @applyFilter="applyCustomFilter($event, 'kd')" />
                  </div>
                  <div class="relative min-w-32 max-w-sm items-center">
                    <DocumentDataTableFilterVolume
                      @applyFilter="applyCustomFilter($event, 'volume')" />
                  </div>
                  <div class="relative min-w-32 max-w-sm items-center">
                    <DocumentDataTableFilterSuggested
                      @applyFilter="applyCustomFilter($event, 'suggested')" />
                  </div>
                </div>
              </div>
              <div class="flex gap-3 items-center">
                <DropdownMenu>
                  <DropdownMenuTrigger>
                    <Button variant="outline">
                      Export
                      <LucideChevronDown
                        :stroke-width="1"
                        class="ml-1"
                        :size="18" />
                    </Button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent>
                    <DropdownMenuItem @click="exportKeywords('suggested')">
                      Export keywords on the brief (.csv)
                    </DropdownMenuItem>
                    <DropdownMenuItem @click="exportKeywords('all')">
                      Export all keywords (.csv)
                    </DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
                <DocumentAddKeywordDialog
                  :briefId="props.briefId"
                  @newKeywordsAdded="newKeywordsAdded" />
              </div>
            </div>
          </div>
        </div>

        <div
          class="flex items-center gap-4 mt-4 mb-2 color-text-muted border-b pb-4"
          v-if="advancedMode">
          <div>
            All Keywords:
            <span class="font-semibold">{{ totalKeywords }}</span>
          </div>
          <div>
            Keywords on the brief:
            <span class="font-semibold">{{ totalSuggestedKeywords }}</span>
          </div>
        </div>

        <div class="relative">
          <Table
            class="color-bg shadow-sm"
            :key="tableKey">
            <TableHeader>
              <TableRow
                v-for="headerGroup in table.getHeaderGroups()"
                :key="headerGroup.id"
                class="h-9">
                <TableHead
                  v-for="header in headerGroup.headers"
                  :key="header.id"
                  :data-pinned="header.column.getIsPinned()"
                  class="align-bottom"
                  :class="
                    cn(
                      {
                        'sticky bg-background/95': header.column.getIsPinned()
                      },
                      header.column.getIsPinned() === 'left'
                        ? 'left-0'
                        : 'right-0',
                      header.id === 'select' ? 'w-8' : '',
                      header.id === 'suggested' ? 'w-auto' : '',
                      header.id === 'score'
                        ? advancedMode
                          ? 'w-24'
                          : 'w-12'
                        : '',
                      header.id === 'intents'
                        ? advancedMode
                          ? 'w-16'
                          : 'w-12'
                        : '',
                      header.id === 'volume'
                        ? advancedMode
                          ? 'w-28'
                          : 'w-24'
                        : '',
                      header.id === 'cosine_similarity'
                        ? advancedMode
                          ? 'w-16'
                          : 'w-16'
                        : '',
                      header.id === 'kd'
                        ? advancedMode
                          ? 'w-20'
                          : 'w-16'
                        : '',
                      header.id === 'values' ? 'w-10' : ''
                    )
                  ">
                  <FlexRender
                    v-if="!header.isPlaceholder"
                    :render="header.column.columnDef.header"
                    :props="header.getContext()" />
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody v-if="loading">
              <template
                v-for="row in advancedMode ? 50 : 200"
                :key="row">
                <TableRow class="h-9">
                  <TableCell
                    v-for="cell in 5 + competitors.length"
                    :key="cell">
                    <Skeleton class="w-full h-3" />
                  </TableCell>
                </TableRow>
              </template>
            </TableBody>
            <TableBody v-else-if="tableData.length === 0">
              <template
                v-for="row in 5"
                :key="row">
                <TableRow class="h-9">
                  <TableCell
                    v-for="cell in 5 + competitors.length"
                    :key="cell">
                    <Skeleton class="w-full h-3 animate-none" />
                  </TableCell>
                </TableRow>
              </template>
            </TableBody>
            <TableBody v-else>
              <template v-if="table.getRowModel().rows?.length">
                <template
                  v-for="row in table.getRowModel().rows"
                  :key="row.id">
                  <TableRow
                    :data-state="row.getIsSelected() && 'selected'"
                    class="h-9">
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

              <TableRow v-else>
                <TableCell
                  :colspan="columns.length"
                  class="h-24 text-center">
                  No results.
                </TableCell>
              </TableRow>
            </TableBody>
          </Table>
          <div
            class="absolute w-full h-full flex items-center justify-center top-0 left-0"
            v-if="!loading && tableData.length === 0">
            <div class="py-6 px-8 color-bg-info-muted flex gap-2">
              <InfoIcon
                :strokeWidth="1"
                :size="24" />
              {{
                props.isNumberOne === true
                  ? 'The page is already at the top rank- #1. No keyword placement suggestions will be generated.'
                  : 'We’re having trouble retrieving data from one or more sources. Please try again later'
              }}
            </div>
          </div>
        </div>
        <div
          class="flex items-center justify-end space-x-4 py-4"
          v-if="advancedMode">
          <div class="color-text-muted text-sm">
            page {{ pagination.pageIndex + 1 }} of {{ table.getPageCount() }}
          </div>
          <div class="space-x-2">
            <Button
              class="px-1 rounded-lg"
              variant="outline"
              size="sm"
              aria-label="First page"
              :disabled="!table.getCanPreviousPage()"
              @click="table.firstPage()">
              <LucideChevronFirst />
            </Button>
            <Button
              class="px-1 rounded-lg"
              variant="outline"
              size="sm"
              aria-label="Previous page"
              :disabled="!table.getCanPreviousPage()"
              @click="table.previousPage()">
              <LucideChevronLeft />
            </Button>
            <Button
              class="px-1 rounded-lg"
              variant="outline"
              size="sm"
              aria-label="Next page"
              :disabled="!table.getCanNextPage()"
              @click="table.nextPage()">
              <LucideChevronRight />
            </Button>
            <Button
              class="px-1 rounded-lg"
              variant="outline"
              size="sm"
              aria-label="Last page"
              :disabled="!table.getCanNextPage()"
              @click="table.lastPage()">
              <LucideChevronLast />
            </Button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import {
  LucideChevronFirst,
  LucideChevronLast,
  LucideChevronLeft,
  LucideChevronRight,
  LucideChevronDown,
  LucideSearch,
  InfoIcon
} from 'lucide-vue-next'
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
  type VisibilityState
} from '@tanstack/vue-table'
import { Button } from '~/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { cn, valueUpdater } from '~/lib/utils'
import DocumentDataTableHeaderCellSuggested from './DataTable/HeaderCell/Suggested.vue'
import DataTableHeaderCellCompetitor from './DataTable/HeaderCell/Competitor.vue'
import DocumentDataTableHeaderCellScore from './DataTable/HeaderCell/Score.vue'
import DocumentDataTableHeaderCellIntent from './DataTable/HeaderCell/Intent.vue'
import DocumentDataTableHeaderCellVolume from './DataTable/HeaderCell/Volume.vue'
import DocumentDataTableHeaderCellKD from './DataTable/HeaderCell/KD.vue'
import DocumentDataTableHeaderCellSimilarity from './DataTable/HeaderCell/Similarity.vue'
import DocumentDataTableCellSuggested from './DataTable/Cell/Suggested.vue'
import DocumentDataTableCellIntent from './DataTable/Cell/Intent.vue'
import DocumentDataTableCellScore from './DataTable/Cell/Score.vue'
import DocumentDataTableCellKD from './DataTable/Cell/KD.vue'
import DocumentDataTableCellSimilarity from './DataTable/Cell/Similarity.vue'
import DocumentDataTableFilterIntent from './DataTable/Filter/Intent.vue'
import DocumentDataTableFilterKD from './DataTable/Filter/KD.vue'
import DocumentDataTableFilterVolume from './DataTable/Filter/Volume.vue'
import DocumentDataTableFilterSuggested from './DataTable/Filter/Suggested.vue'
import DocumentDataTableFilterSimilarity from './DataTable/Filter/Similarity.vue'
import { useToast } from '@/components/ui/toast'
import type { Scoring } from '~/types/metadata'

const { toast } = useToast()
const route = useRoute()

const props = defineProps<{
  data: KeywordData[]
  briefId?: string | number
  competitors: Competitor[]
  mode: string
  loading?: boolean
  isNumberOne?: boolean
  show_similarity?: boolean
  scoring?: Scoring
}>()

const document_id = (props.briefId as string) ?? (route.params.id as string)

const loading = ref(props.loading ?? false)
watch(
  () => props.loading,
  (newData) => {
    loading.value = newData
  },
  { deep: true }
)

const tableData = ref([...props.data])
const tableKey = ref(0)
watch(
  () => props.data,
  (newData) => {
    tableData.value = [...newData]
  },
  { deep: true }
)

const competitors = props.competitors

const advancedMode = props.mode === 'advanced'

const emit = defineEmits([
  'suggestionStatusChange',
  'scoreValuesSave',
  'newKeywordsAdded'
])

const totalKeywords = computed(() => tableData.value.length)
const totalSuggestedKeywords = computed(
  () => tableData.value.filter((item) => item.suggested === true).length
)

const columnHelper = createColumnHelper<KeywordData>()

let columns: any[] = []

if (advancedMode) {
  columns.push(
    columnHelper.accessor('select', {
      header: ({ table }) => {
        const childElement = h(Checkbox, {
          modelValue:
            table.getIsAllPageRowsSelected() ||
            (table.getIsSomePageRowsSelected() && 'indeterminate'),
          'onUpdate:modelValue': (value) =>
            table.toggleAllPageRowsSelected(!!value),

          ariaLabel: 'Select all'
        })

        return h(
          'div',
          { class: 'flex h-9 items-center cursor-pointer w-8' },
          childElement
        )
      },
      cell: ({ row }) =>
        h(Checkbox, {
          modelValue: row.getIsSelected(),
          'onUpdate:modelValue': (value) => row.toggleSelected(!!value),
          ariaLabel: 'Select row'
        })
    })
  )
  columns.push(
    columnHelper.accessor('suggested', {
      enablePinning: true,
      header: ({ column }) => {
        return h(DocumentDataTableHeaderCellSuggested, {
          onButtonClick: () =>
            column.toggleSorting(column.getIsSorted() === 'asc'),
          onBulkChangeStatus: bulkChangeStatus,
          rowsSelected: table.getSelectedRowModel().rows.length > 0
        })
      },
      cell: ({ row, cell }) => {
        return h(DocumentDataTableCellSuggested, {
          suggestion: row.original,
          onSuggestionStatusChange: suggestionChanged
        })
      },
      filterFn: (row, columnId, filterValue: string[]) => {
        if (filterValue.length === 0) {
          return true
        }
        const suggested = row.original.suggested ?? false

        if (filterValue.includes('B') && suggested) {
          return true
        }
        if (filterValue.includes('U') && !suggested) {
          return true
        }
        return false
      }
    })
  )
}

columns.push(
  columnHelper.accessor('keyword', {
    header: ({ column }) => {
      return h(
        'div',
        { class: 'text-left relative' },
        h(
          Button,
          {
            variant: 'ghost',
            onClick: () => column.toggleSorting(column.getIsSorted() === 'asc'),
            class: 'cursor-pointer text-xs color-text-muted px-1'
          },
          () => ['Keyword']
        )
      )
    },
    cell: ({ row }) => h('div', { class: '' }, row.getValue('keyword')),
    enableHiding: true,
    isVisible: false
  })
)

columns.push(
  columnHelper.accessor('score', {
    header: ({ column }) => {
      return h(DocumentDataTableHeaderCellScore, {
        onButtonClick: () => {
          column.toggleSorting(column.getIsSorted() === 'asc')
        }
      })
    },
    cell: ({ row }) => {
      return h(DocumentDataTableCellScore, {
        score: row.getValue('score')
      })
    },
    filterFn: (row, columnId, filterValue: number[]) => {
      const rowValue: number = row.getValue(columnId)
      const score = Math.round(rowValue * 100)
      if (filterValue.length < 2) {
        return true
      }
      return score >= filterValue[0] && score <= filterValue[1]
    }
  })
)

columns.push(
  columnHelper.accessor('intents', {
    header: ({ column }) => {
      return h(DocumentDataTableHeaderCellIntent, {
        onButtonClick: () =>
          column.toggleSorting(column.getIsSorted() === 'asc')
      })
    },
    cell: ({ row }) => {
      const rowValue = row.getValue('intents')
      const childElement = h(DocumentDataTableCellIntent, {
        class: '',
        intents: rowValue
      })
      return h(
        'div',
        { class: 'flex gap-2 text-xs cursor-pointer w-8' },
        childElement
      )
    },
    filterFn: (row, columnId, filterValue: string[]) => {
      const cellValue: [] = row.getValue(columnId)
      if (filterValue.length === 0) {
        return true
      }
      return cellValue.some((item) => filterValue.includes(item))
    }
  })
)

columns.push(
  columnHelper.accessor('volume', {
    header: ({ column }) => {
      return h(DocumentDataTableHeaderCellVolume, {
        onButtonClick: () =>
          column.toggleSorting(column.getIsSorted() === 'asc')
      })
    },
    cell: ({ row }) =>
      h('div', { class: 'text-center' }, row.getValue('volume')),
    filterFn: (row, columnId, filterValue: number[]) => {
      const cellValue: number = row.getValue(columnId)
      if (filterValue.length === 0) {
        return true
      }
      if (filterValue.length === 1) {
        return cellValue > filterValue[0]
      }
      return cellValue > filterValue[0] && cellValue < filterValue[1]
    }
  })
)

columns.push(
  columnHelper.accessor('kd', {
    header: ({ column }) => {
      return h(DocumentDataTableHeaderCellKD, {
        onButtonClick: () =>
          column.toggleSorting(column.getIsSorted() === 'asc')
      })
    },
    cell: ({ row }) => {
      const rowValue = row.getValue('kd')
      const childElement = h(DocumentDataTableCellKD, {
        class: '',
        kd: rowValue
      })
      return h('div', { class: 'flex gap-2 cursor-pointer w-8' }, childElement)
    }
  })
)

if (props.show_similarity) {
  columns.push(
    columnHelper.accessor(
      (row) => {
        // If no real similarity value exists, provide a test value
        // This block is for testing and should be removed in production
        if (
          row.cosine_similarity === undefined ||
          row.cosine_similarity === null
        ) {
          // Generate a random similarity between 20-95% based on keyword length
          // This is just for demonstration purposes
          const keywordLength = row.keyword.length
          let testSimilarity = (keywordLength % 5) * 0.2 + 0.2 // Values between 0.20 and 0.99

          // Ensure the value doesn't exceed 0.95
          return Math.min(testSimilarity, 0.95)
        }

        return row.cosine_similarity || 0
      },
      {
        id: 'cosine_similarity',
        header: ({ column }) => {
          return h(DocumentDataTableHeaderCellSimilarity, {
            onButtonClick: () =>
              column.toggleSorting(column.getIsSorted() === 'asc')
          })
        },
        cell: ({ getValue }) => {
          return h(DocumentDataTableCellSimilarity, {
            similarity: getValue()
          })
        },
        filterFn: (row, columnId, filterValue: number[]) => {
          const cellValue = row.getValue(columnId) as number
          if (filterValue.length === 0) {
            return true
          }
          if (filterValue.length === 1) {
            return cellValue * 100 > filterValue[0]
          }
          return (
            cellValue * 100 > filterValue[0] && cellValue * 100 < filterValue[1]
          )
        }
      }
    )
  )
}

competitors.forEach((item: Competitor, index: number) => {
  columns.push(
    columnHelper.accessor(`values`, {
      header: () => {
        const childElement = h(DataTableHeaderCellCompetitor, {
          class: '',
          competitor: item
        })
        return h(
          'div',
          {
            class: 'cursor-pointer w-4 flex items-center justify-center  '
          },
          childElement
        )
      },
      cell: ({ row }) => {
        const values: number[] = row.getValue('values')
        return h(
          'div',
          { class: 'text-center w-4 flex items-center justify-center' },
          values[index]
        )
      }
    })
  )
})

const sorting = ref<SortingState>([
  { id: 'score', desc: true },
  { id: 'cosine_similarity', desc: true }
])
const columnFilters = ref<ColumnFiltersState>([])
const columnVisibility = ref<VisibilityState>({
  keyword: advancedMode ? false : true
})
const rowSelection = ref({})
const expanded = ref<ExpandedState>({})
const pagination = ref({
  pageIndex: 0, //initial page index
  pageSize: 100 //default page size
})

const applyCustomFilter = (value: [], columnId: string) => {
  const filters = [...table.getState().columnFilters]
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

const table = useVueTable({
  data: tableData,
  columns,
  autoResetPageIndex: false,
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
    const newPaginationState =
      typeof updater === 'function'
        ? updater(pagination.value) // Resolve the updater function
        : updater
    pagination.value = newPaginationState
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
})

const downloadCSV = (csvContent: string, filename: string) => {
  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' })
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.setAttribute('download', filename)
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
}

const exportKeywords = (type: 'all' | 'suggested') => {
  const data =
    type === 'all'
      ? tableData.value
      : tableData.value.filter((row) => row.suggested)

  const headers = [
    'Keyword',
    'Score',
    'Intents',
    'Volume',
    'KD',
    ...(props.show_similarity ? ['Similarity'] : []),
    ...(type === 'all' ? ['Suggested', 'AI Suggested'] : ['AI Suggested']),
    ...competitors.map((c) => c.name)
  ]

  const csvContent = [
    headers.join(','),
    ...data.map((row) => {
      // Calculate similarity value for CSV export
      let similarityValue = 0
      if (props.show_similarity) {
        if (
          row.cosine_similarity !== null &&
          row.cosine_similarity !== undefined
        ) {
          similarityValue = Math.round(row.cosine_similarity * 100)
        } else {
          // Generate test data (same logic as in column accessor)
          const keywordLength = row.keyword.length
          let testSimilarity = (keywordLength % 5) * 0.2 + 0.2
          similarityValue = Math.round(Math.min(testSimilarity, 0.95) * 100)
        }
      }

      return [
        `"${row.keyword}"`,
        Math.round(row.score * 100),
        `"${row.intents.join(';')}"`,
        row.volume,
        row.kd,
        ...(props.show_similarity ? [`${similarityValue}%`] : []),
        ...(type === 'all'
          ? [
              row.suggested ? 'true' : 'false',
              row.ai_suggested ? 'true' : 'false'
            ]
          : [row.ai_suggested ? 'true' : 'false']),
        ...row.values.slice(0, competitors.length)
      ].join(',')
    })
  ].join('\n')

  downloadCSV(csvContent, `${type}_keywords.csv`)
}

const suggestionChanged = (suggestion: KeywordData, status: boolean) => {
  tableData.value = tableData.value.map((item) => {
    if (item.keyword != suggestion.keyword) {
      return item
    }
    return { ...item, suggested: status }
  })

  emit('suggestionStatusChange', suggestion, status)
}

const refreshTable = () => {
  tableKey.value++
  sorting.value = [
    { id: 'score', desc: true },
    { id: 'cosine_similarity', desc: true }
  ] // Sort by "score, similarity" in descending order
  loading.value = false
}

const newKeywordsAdded = (keywords: KeywordData[]) => {
  keywords.forEach((keyword) => {
    const index = tableData.value.findIndex((item) => item.id === keyword.id)
    if (index !== -1) {
      // Replace the existing item reactively
      tableData.value = tableData.value.map((item) =>
        item.id === keyword.id ? keyword : item
      )
    } else {
      // Add new item to the beginning
      tableData.value = [keyword, ...tableData.value]
    }
  })
  emit('newKeywordsAdded', keywords)
  refreshTable()
}

const scoreSlidersChange = (event: any) => {
  loading.value = true

  setTimeout(() => {
    const scoreConstants = Object.fromEntries(
      Object.keys(event).map((key) => [key, event[key][0]])
    )

    tableData.value = tableData.value.map((item) => {
      const score = getCalculatedScore(item, scoreConstants)
      return { ...item, score: score }
    })
    refreshTable()
  }, 100)
}

const scoreValuesSave = (event: any) => {
  const scoreConstants = Object.fromEntries(
    Object.keys(event).map((key) => [key, event[key][0]])
  )
  emit('scoreValuesSave', scoreConstants)
}

const bulkChangeStatus = async (status: boolean) => {
  const selectedData = table.getSelectedRowModel().rows
  const selectedIDS = selectedData.map((e) => {
    return e.original.id
  })

  try {
    const data: any = await $fetch(`/api/documents/${document_id}/bulkEdit`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: {
        keyword_ids: selectedIDS,
        brief_keyword_data: {
          suggested: status
        }
      }
    })

    selectedData.forEach((element) => {
      suggestionChanged(element.original, status)
    })
    table.resetRowSelection()
    toast({
      title: 'Suggestion status changed'
    })
  } catch (error) {
    //suggestion.suggested = !suggestion.suggested
    toast({
      variant: 'destructive',
      title: 'Server error'
    })
  }
}
</script>

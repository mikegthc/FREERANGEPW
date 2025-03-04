<template>
  <div>
    <div class="flex gap-2 items-center py-4">
      <Input
        class="max-w-sm"
        placeholder="Filter urls..."
        :model-value="table.getColumn('url')?.getFilterValue() as string"
        @update:model-value="table.getColumn('url')?.setFilterValue($event)" />
      <DropdownMenu>
        <DropdownMenuTrigger as-child>
          <Button
            variant="outline"
            class="ml-auto">
            Columns
            <LucideChevronDown class="ml-2 h-4 w-4" />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end">
          <DropdownMenuCheckboxItem
            v-for="column in table
              .getAllColumns()
              .filter((column) => column.getCanHide())"
            :key="column.id"
            class="capitalize"
            :checked="column.getIsVisible()"
            @update:checked="
              (value) => {
                column.toggleVisibility(!!value)
              }
            ">
            {{ column.id }}
          </DropdownMenuCheckboxItem>
        </DropdownMenuContent>
      </DropdownMenu>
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
          <template v-if="table.getRowModel().rows?.length">
            <template
              v-for="row in table.getRowModel().rows"
              :key="row.id">
              <TableRow
                :data-state="row.getIsSelected() && 'selected'"
                class="h-14">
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
    </div>
    <div class="flex items-center justify-end space-x-2 py-4">
      <div class="flex-1 text-sm text-muted-foreground">
        {{ table.getFilteredSelectedRowModel().rows.length }} of
        {{ table.getFilteredRowModel().rows.length }} row(s) selected.
      </div>
      <div class="space-x-2">
        <Button
          variant="ghost"
          size="sm"
          :disabled="!table.getCanPreviousPage()"
          @click="table.previousPage()">
          <LucideChevronLeft />
        </Button>
        <Button
          variant="ghost"
          size="sm"
          :disabled="!table.getCanNextPage()"
          @click="table.nextPage()">
          <LucideChevronRight />
        </Button>
      </div>
    </div>
  </div>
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
  type VisibilityState
} from '@tanstack/vue-table'
import { Button } from '~/components/ui/button'
import { Checkbox } from '~/components/ui/checkbox'
import { cn, valueUpdater } from '~/lib/utils'
import {
  LucideChevronDown,
  LucideChevronLeft,
  LucideChevronRight,
  LucideEllipsis
} from 'lucide-vue-next'

export interface Pages {
  id: string
  url: string
  focus_keyword: string
  type: string
  country: string
  language: string
  last_change: string
}

const data: Pages[] = [
  {
    id: 'm5gr84i9',
    url: 'https://allianz.de/auto/kfz-versicherung/elektroauto-versicherung/',
    focus_keyword: 'E-Auto Versicherung',
    type: 'Product',
    country: 'Germany',
    language: 'German',
    last_change: '22.05.2024'
  },
  {
    id: '3u1reuv4',
    url: 'https://allianz.de/auto/kfz-versicherung/elektroauto-versicherung/',
    focus_keyword: 'E-Auto Versicherung',
    type: 'Product',
    country: 'Germany',
    language: 'German',
    last_change: '22.05.2024'
  },
  {
    id: 'derv1ws0',
    url: 'https://allianz.de/auto/kfz-versicherung/elektroauto-versicherung/',
    focus_keyword: 'E-Auto Versicherung',
    type: 'Product',
    country: 'Germany',
    language: 'German',
    last_change: '22.05.2024'
  },
  {
    id: '5kma53ae',
    url: 'https://allianz.de/auto/kfz-versicherung/elektroauto-versicherung/',
    focus_keyword: 'E-Auto Versicherung',
    type: 'Product',
    country: 'Germany',
    language: 'German',
    last_change: '22.05.2024'
  },
  {
    id: 'bhqecj4p',
    url: 'https://allianz.de/auto/kfz-versicherung/elektroauto-versicherung/',
    focus_keyword: 'E-Auto Versicherung',
    type: 'Product',
    country: 'Germany',
    language: 'German',
    last_change: '22.05.2024'
  }
]

const columnHelper = createColumnHelper<Pages>()

const columns = [
  columnHelper.display({
    id: 'select',
    header: ({ table }) =>
      h(Checkbox, {
        checked:
          table.getIsAllPageRowsSelected() ||
          (table.getIsSomePageRowsSelected() && 'indeterminate'),
        'onUpdate:checked': (value) => table.toggleAllPageRowsSelected(!!value),
        ariaLabel: 'Select all'
      }),
    cell: ({ row }) => {
      return h(Checkbox, {
        checked: row.getIsSelected(),
        'onUpdate:checked': (value) => row.toggleSelected(!!value),
        ariaLabel: 'Select row'
      })
    },
    enableSorting: false,
    enableHiding: false
  }),
  columnHelper.accessor('url', {
    enablePinning: true,
    header: 'Status',
    cell: ({ row }) => h('div', { class: 'lowercase' }, row.getValue('url'))
  }),
  columnHelper.accessor('focus_keyword', {
    header: ({ column }) => {
      return h(
        Button,
        {
          variant: 'ghost',
          onClick: () => column.toggleSorting(column.getIsSorted() === 'asc')
        },
        () => ['Focus Keyword', h(LucideEllipsis, { class: 'ml-2 h-4 w-4' })]
      )
    },
    cell: ({ row }) => h('div', { class: '' }, row.getValue('focus_keyword'))
  }),
  columnHelper.accessor('type', {
    header: () => h('div', { class: 'text-left' }, 'Type'),
    cell: ({ row }) => h('div', { class: '' }, row.getValue('type'))
  }),
  columnHelper.accessor('country', {
    header: () => h('div', { class: 'text-left' }, 'Country'),
    cell: ({ row }) => h('div', { class: '' }, row.getValue('country'))
  }),
  columnHelper.accessor('language', {
    header: () => h('div', { class: 'text-left' }, 'Language'),
    cell: ({ row }) => h('div', { class: '' }, row.getValue('language'))
  }),
  columnHelper.accessor('last_change', {
    header: () => h('div', { class: 'text-left' }, 'Last Change'),
    cell: ({ row }) => h('div', { class: '' }, row.getValue('last_change'))
  })
]

const sorting = ref<SortingState>([])
const columnFilters = ref<ColumnFiltersState>([])
const columnVisibility = ref<VisibilityState>({})
const rowSelection = ref({})
const expanded = ref<ExpandedState>({})

const table = useVueTable({
  data,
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
    }
  }
})
</script>

<style scoped></style>

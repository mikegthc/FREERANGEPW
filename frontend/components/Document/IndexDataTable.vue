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
          Are you sure you want to delete "{{
            documentToDelete?.name ||
            `${documentToDelete?.keyword} (${documentToDelete?.language})`
          }}"? This action cannot be undone.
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
  type VisibilityState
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
  LucideShoppingBag
} from 'lucide-vue-next'
import { Document } from '~/types/document'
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

const columnHelper = createColumnHelper<Document>()

const documentToDelete = ref<Document | null>(null)

// Add flag-icons CSS
useHead({
  link: [
    {
      rel: 'stylesheet',
      href: 'https://cdn.jsdelivr.net/gh/lipis/flag-icons@6.11.0/css/flag-icons.min.css'
    }
  ]
})

const getDocumentIcon = (pageType) => {
  const iconMap = {
    advisory: LucideFileText,
    blog: LucideNewspaper,
    product: LucideShoppingBag
  }
  return iconMap[pageType] || LucideFileText
}

const columns = [
  {
    accessorKey: 'name',
    header: () =>
      h('div', { class: 'text-left color-text-muted pl-4' }, 'Name'),
    cell: ({ row }) => {
      const doc = row.original
      const displayName = doc.name || `${doc.keyword} (${doc.language})`
      const DocumentIcon = getDocumentIcon(doc.page_type)

      return h('div', { class: 'flex items-center gap-3 pl-4' }, [
        h(DocumentIcon, {
          class: 'h-5 w-5 color-icon-muted flex-shrink-0',
          strokeWidth: '1',
          size: '20'
        }),
        h(
          'a',
          {
            href: `/documents/${doc.id.toString()}`,
            class: 'hover:underline cursor-pointer font-medium'
          },
          displayName
        )
      ])
    }
  },
  {
    accessorKey: 'keyword',
    header: () =>
      h('div', { class: 'text-left color-text-muted' }, 'Focus Keyword'),
    cell: ({ row }) => {
      const keyword = row.getValue('keyword')
      return h(
        'div',
        {
          class: 'text-left text-sm color-text-muted'
        },
        keyword
      )
    }
  },
  {
    accessorKey: 'url',
    header: () => h('div', { class: 'text-left color-text-muted' }, 'URL'),
    cell: ({ row }) => {
      return h('div', { class: 'text-left' }, row.getValue('url'))
    }
  },
  {
    accessorKey: 'page_type',
    header: () => h('div', { class: 'text-left color-text-muted' }, 'Type'),
    cell: ({ row }) => {
      const pageType = row.getValue('page_type')
      const variantMap = {
        advisory: 'secondary',
        blog: 'default',
        product: 'outline'
      }
      return h(
        'div',
        {
          class: 'text-left text-sm color-text-muted capitalize'
        },
        pageType
      )
    }
  },
  {
    accessorKey: 'country',
    header: () =>
      h('div', { class: 'text-center color-text-muted' }, 'Country'),
    cell: ({ row }) => {
      const country = row.getValue('country')
      return h(
        'div',
        {
          class: 'relative flex items-center justify-center group cursor-help'
        },
        [
          h('span', {
            class: `fi fi-${country.toLowerCase()}`,
            'aria-label': country.toUpperCase()
          }),
          h(
            'div',
            {
              class:
                'absolute bottom-full mb-2 hidden group-hover:block bg-popover text-popover-foreground text-sm px-2 py-1 rounded shadow-md'
            },
            country.toUpperCase()
          )
        ]
      )
    }
  },
  {
    accessorKey: 'language',
    header: () =>
      h('div', { class: 'text-center color-text-muted' }, 'Language'),
    cell: ({ row }) => {
      const language = row.getValue('language')
      const languageMap = {
        de: 'German',
        en: 'English',
        cs: 'Czech'
      }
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
              'aria-label': languageMap[language]
            },
            language.toUpperCase()
          ),
          h(
            'div',
            {
              class:
                'absolute bottom-full mb-2 hidden group-hover:block bg-popover text-popover-foreground text-sm px-2 py-1 rounded shadow-md whitespace-nowrap'
            },
            languageMap[language]
          )
        ]
      )
    }
  },
  {
    accessorKey: 'creation_date',
    header: () =>
      h('div', { class: 'text-left color-text-muted' }, 'Creation Date'),
    cell: ({ row }) => {
      const creation_date = row.getValue('creation_date')
      const formattedDate = new Date(creation_date)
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
    cell: ({ row }) => {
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
                    () => [
                      h(LucideTrash, { class: 'mr-2 h-4 w-4' }),
                      'Delete Document'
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

const sorting = ref<SortingState>([])

const columnVisibility = ref<VisibilityState>({})
const globalFilter = ref<string>('')
const rowSelection = ref({})
const expanded = ref<ExpandedState>({})
const pagination = ref({
  pageIndex: 0, //initial page index
  pageSize: 15 //default page size
})

const documentStore = useDocumentStore()
const { toast } = useToast()

// Fetch documents when component mounts
onMounted(async () => {
  await documentStore.fetchDocuments()
})

// Watch for changes in documents and refresh table
watch(
  () => documentStore.documents,
  () => {
    table.value?.setRowModel()
  },
  { deep: true }
)

const table = useVueTable({
  get data() {
    return documentStore.documents
  },
  columns,
  getCoreRowModel: getCoreRowModel(),
  getPaginationRowModel: getPaginationRowModel(),
  getSortedRowModel: getSortedRowModel(),
  getFilteredRowModel: getFilteredRowModel(),
  getExpandedRowModel: getExpandedRowModel(),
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
    get columnVisibility() {
      return columnVisibility.value
    },
    get rowSelection() {
      return rowSelection.value
    },
    get globalFilter() {
      return globalFilter.value
    },
    get expanded() {
      return expanded.value
    },
    get pagination() {
      return pagination.value
    }
  }
})

const onGlobalFilterChange = (e: string) => {
  globalFilter.value = e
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
</script>

<style scoped></style>

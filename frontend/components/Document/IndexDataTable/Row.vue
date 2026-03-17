<template>
  <TableRow
    :data-state="row.getIsSelected() && 'selected'"
    class="h-14 hover:bg-muted/50 cursor-pointer"
    :class="tableRowClass(row)"
    @click="tableRowClicked(row, $event)">
    <TableCell class="p-4 py-3">
      <div class="flex items-center gap-4 group">
        <div class="relative">
          <div
            class="bg-blue-50 border border-blue-100 rounded-md w-10 h-10 flex items-center justify-center shrink-0 select-text"
            v-if="mode === 'seo_brief'">
            <LucideFileChartColumn class="w-6 h-6 text-blue-600" />
          </div>
          <div
            class="bg-amber-50 border border-amber-100 rounded-md w-10 h-10 flex items-center justify-center shrink-0 select-text"
            v-else>
            <LucideFilePen class="w-6 h-6 text-amber-700" />
            <TooltipProvider v-if="row.original.brief_display">
              <Tooltip>
                <TooltipTrigger as-child>
                  <button
                    class="absolute -bottom-1 -right-1 cursor-default"
                    :aria-label="`Uses SEO Brief: ${getIDString(String(row.original.brief_id), 'SB')}`">
                    <IconFileAnalyticsFilled
                      stroke-width="1"
                      class="w-4 h-4 text-blue-700" />
                  </button>
                </TooltipTrigger>
                <TooltipContent>
                  <p>
                    Uses SEO Brief:
                    <br />
                    #{{ getIDString(String(row.original.brief_id), 'SB') }}
                    - SEO Brief
                    {{ getIDString(String(row.original.brief_id), 'SB') }}
                    <br />
                    <NuxtLink
                      :to="`/documents/${row.original.brief_id}`"
                      class="text-white">
                      Go to SEO Brief →
                    </NuxtLink>
                  </p>
                </TooltipContent>
              </Tooltip>
            </TooltipProvider>
          </div>
        </div>
        <div class="flex items-center gap-4">
          <div class="flex flex-col self-stretch gap-0">
            <div class="text-xs text-muted-foreground">
              {{
                getIDString(
                  String(row.original.id),
                  mode === 'seo_brief' ? '#SB' : '#CO'
                )
              }}
            </div>
            <div class="font-semibold flex items-center gap-2">
              <span class="font-normal text-foreground truncate">
                {{ row.original.title }}
              </span>
              <div
                class="flex h-4 py-0 px-1.5 justify-center items-center text-xs color-bg-elevated rounded-3xl color-text-muted uppercase">
                <TooltipProvider>
                  <Tooltip>
                    <TooltipTrigger as-child>
                      <button
                        class="cursor-default"
                        :aria-label="`Language: ${languages[row.original.language]}`">
                        {{ row.original.language }}
                      </button>
                    </TooltipTrigger>
                    <TooltipContent>
                      <p>
                        {{ languages[row.original.language] }}
                      </p>
                    </TooltipContent>
                  </Tooltip>
                </TooltipProvider>
              </div>
              <div>
                <div class="relative flex items-center justify-center group">
                  <TooltipProvider>
                    <Tooltip>
                      <TooltipTrigger as-child>
                        <button
                          class="cursor-default"
                          :aria-label="`Country: ${countries[row.original.country.toLowerCase()]}`">
                          <span
                            class="h-4 rounded-full opacity-50 fi fis"
                            style="width: 16px; height: 16px"
                            :class="`fi-${(
                              row.original.country || ''
                            ).toLowerCase()}`"
                            :aria-label="`fi fi-${(
                              row.original.country || ''
                            ).toUpperCase()}`"></span>
                        </button>
                      </TooltipTrigger>
                      <TooltipContent>
                        <p>
                          {{ countries[row.original.country.toLowerCase()] }}
                        </p>
                      </TooltipContent>
                    </Tooltip>
                  </TooltipProvider>
                </div>
              </div>
            </div>
            <div class="flex items-center gap-2 color-text-muted">
              <span class="line-clamp-1">
                {{ row.original.focus_keyword }}
              </span>
            </div>
            <div class="flex items-center gap-1.5 group">
              <span
                class="truncate text-muted-foreground text-xs group-hover:text-foreground transition-colors">
                {{ row.original.tracked_page_url }}
              </span>
              <a
                class="invisible group-hover:visible"
                @click.stop
                :aria-label="`Open tracked page: ${row.original.tracked_page_url}`"
                :href="row.original.tracked_page_url || ''"
                target="_blank">
                <LucideExternalLink class="w-3 h-3" />
              </a>
            </div>
          </div>
        </div>
      </div>
    </TableCell>
    <TableCell class="px-0">
      <div
        class="flex flex-col items-center justify-center w-full gap-2 color-text-muted py-4 px-2 text-sm min-w-[140px]">
        <DocumentIndexDataTableCellProject
          :project-id="row.original.project_id"
          :document-id="Number(row.original.id)" />
      </div>
    </TableCell>
    <TableCell>
      <div
        class="flex flex-col items-center justify-center w-full gap-2 color-text-muted py-4 px-2 text-xs">
        <TooltipProvider>
          <Tooltip>
            <TooltipTrigger as-child>
              <button class="cursor-default">
                <Avatar
                  class="h-8 w-8"
                  :aria-label="`Author: ${row.original.created_by_name}`">
                  <AvatarFallback :title="row.original.created_by_name || ''">
                    {{ getInitials(row.original.created_by_name || '') }}
                  </AvatarFallback>
                </Avatar>
              </button>
            </TooltipTrigger>
            <TooltipContent>
              <p>
                {{ row.original.created_by_name }}
              </p>
            </TooltipContent>
          </Tooltip>
        </TooltipProvider>
      </div>
    </TableCell>
    <TableCell v-if="mode === 'seo_brief' && isMultipleTenants">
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
        <TooltipProvider>
          <Tooltip>
            <TooltipTrigger as-child>
              <button class="cursor-default">
                {{ formatRelativeTime(row.original.created_at) }}
              </button>
            </TooltipTrigger>
            <TooltipContent>
              <p>
                <strong>Created:</strong>
                {{ formatDateTime(row.original.created_at) }}
                <br />
                <strong>Updated:</strong>
                {{ formatDateTime(row.original.updated_at) }}
              </p>
            </TooltipContent>
          </Tooltip>
        </TooltipProvider>
      </div>
    </TableCell>
    <TableCell
      v-if="
        row.original.status !== 'processing' &&
        row.original.status !== 'running'
      ">
      <TooltipProvider v-if="row.original.status === 'failed'">
        <Tooltip>
          <TooltipTrigger as-child>
            <button
              class="inline-flex items-center gap-1 py-0.5 px-2 capitalize rounded-md bg-red-50 text-red-700 cursor-default">
              <LucideXCircle
                v-if="row.original.status === 'failed'"
                :size="14" />
              {{ row.original.status }}
            </button>
          </TooltipTrigger>
          <TooltipContent class="max-w-sm">
            <p>
              {{
                row.original.analysis_metadata?.process_error ||
                'Report creation failed'
              }}
            </p>
          </TooltipContent>
        </Tooltip>
      </TooltipProvider>
      <div
        v-else
        class="inline-flex items-center gap-1 py-0.5 px-2 capitalize rounded-md"
        :class="{
          'bg-green-50 text-green-700': row.original.status === 'completed',
          'bg-yellow-50 text-yellow-700': row.original.status === 'draft'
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
              @click="emit('renameDocument', row.original)"
              class="cursor-pointer">
              <LucideFileEdit class="mr-2 h-4 w-4" />
              Rename
            </DropdownMenuItem>
            <DropdownMenuItem
              @click="emit('deleteDocument', row.original)"
              class="text-red-600 cursor-pointer">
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
        :status="data?.status"
        :progress="data?.progress"
        :currentTask="data?.current_task"
        :taskInfo="data?.task_info"
        :compact="true"
        :showSteps="false"
        :showActions="false"
        :showLabel="true" />
    </TableCell>
  </TableRow>
</template>

<script setup lang="ts">
import { type Row } from '@tanstack/vue-table'
import {
  LucideMoreHorizontal,
  LucideTrash,
  LucideCheckCircle2,
  LucideXCircle,
  LucideLoader2,
  LucideCircle,
  LucideFileChartColumn,
  LucideFilePen,
  LucideExternalLink,
  LucideCircleDotDashed,
  LucideFileEdit
} from 'lucide-vue-next'
import { IconFileAnalyticsFilled } from '@tabler/icons-vue'

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger
} from '~/components/ui/dropdown-menu'

import { Avatar, AvatarFallback } from '~/components/ui/avatar'
import { useApi } from '~/composables/useApi'

import ProcessingStatus from '../ProcessingStatus.vue'
import Button from '../../ui/button/Button.vue'

import { getIDString, getInitials, formatRelativeTime } from '~/utils'
import { countries, languages, statuses } from '~/constants/general'

import { useDocumentStore } from '~/store/document'
import type { ApiDocument } from '../IndexDataTable.vue'

import { usePolling } from '~/composables/usePolling'
import { DocumentService } from '~/services/documentService'
import { useContentsStore } from '~/store/contents'
import type { ContentDocument } from '~/types/content'

const documentStore = useDocumentStore()
const contentsStore = useContentsStore()

const fakeProcessingStep = ref(0)
const fakeProcessingSteps = [
  { name: 'Initializing', progress: 0, status: 'processing' },
  { name: 'Loading Content', progress: 20, status: 'processing' },
  { name: 'Analyzing Structure', progress: 40, status: 'processing' },
  { name: 'Generating Suggestions', progress: 60, status: 'processing' },
  { name: 'Finalizing', progress: 80, status: 'processing' },
  { name: 'Finalizing', progress: 100, status: 'completed' }
]

const { row, mode, isMultipleTenants } = defineProps<{
  row: any
  mode: 'seo_brief' | 'content_optimizer'
  isMultipleTenants: boolean
}>()

const emit = defineEmits<{
  (e: 'deleteDocument', document: ApiDocument): void
  (e: 'renameDocument', document: Document | ContentDocument): void
}>()

const tableRowClass = (row: Row<ApiDocument>) => {
  if (row.original.status === 'processing') {
    return 'dark:bg-blue-950/10 cursor-wait'
  } else if (row.original.status === 'failed') {
    return 'cursor-not-allowed'
  } else if (row.original.status === 'completed') {
    return 'cursor-pointer'
  }
}

const getTenantName = (id: number) => {
  const tenant = documentStore.tenants.find((e) => e.id === id)
  return tenant ? tenant.name : '-'
}

const tableRowClicked = (row: Row<ApiDocument>, event?: Event) => {
  if (event && (event.target as HTMLElement).closest('button')) {
    return
  }

  if (['completed', 'draft'].includes(row.original.status)) {
    if (mode === 'seo_brief') {
      navigateTo(`/documents/${row.original.id.toString()}`)
    } else {
      navigateTo(`/content/${row.original.id.toString()}`)
    }
  }
}

const pollFn = async () => {
  let response: any = null
  if (mode === 'seo_brief') {
    response = await DocumentService.getDocumentProcessingStatus(
      row.original.id.toString()
    )
  } else {
    // Fake processing if mode is not seo_brief and brief_display is true
    if (row.original.brief_display) {
      fakeProcessingStep.value++
      response =
        fakeProcessingStep.value < fakeProcessingSteps.length
          ? fakeProcessingSteps[fakeProcessingStep.value]
          : null
    } else {
      response = await DocumentService.processingStatusContentDocument(
        row.original.id.toString()
      )
    }

    if (
      response &&
      (response.status === 'completed' || response.status === 'failed')
    ) {
      contentsStore.changeContentDocumentStatus(
        row.original.id.toString(),
        response.status === 'completed' ? 'draft' : 'failed'
      )
    }
  }

  if (
    response &&
    (response.status === 'completed' || response.status === 'failed')
  ) {
    documentStore.updateDocument(row.original.id.toString(), {
      status: response.status === 'completed' ? 'draft' : 'failed'
    })
  }
  return response
}

const { data, start, stop, isPolling, error } = usePolling(pollFn, 2000, {
  immediate: false,
  stopWhen: (data) => data.status === 'completed' || data.status === 'failed'
})

watch(
  () => row.original.status,
  async (status) => {
    if (status === 'initializing' || status === 'initialized') {
      let success: any = null
      if (mode === 'seo_brief') {
        success = await DocumentService.processDocument(
          row.original.id.toString()
        )

        if (success) {
          documentStore.updateDocument(row.original.id.toString(), {
            status: 'processing'
          })
        } else {
          documentStore.updateDocument(row.original.id.toString(), {
            status: 'failed'
          })
        }
      } else {
        success = await DocumentService.processContentDocument(
          row.original.id.toString()
        )

        if (success) {
          contentsStore.changeContentDocumentStatus(
            row.original.id.toString(),
            'processing'
          )
        }
      }
    } else if (status === 'processing' || status === 'running') {
      start()
    } else if (status === 'completed' || status === 'draft') {
      stop()
    }
  },
  { immediate: true }
)
</script>

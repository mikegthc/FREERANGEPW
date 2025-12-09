<template>
  <Sheet
    :open="isOpen"
    @update:open="onClose">
    <SheetContent class="border-l w-[740px] sm:max-w-[740px] p-0">
      <SheetHeader class="border-b px-4 py-3">
        <SheetTitle>
          <div class="flex items-center gap-2">
            <LucideFolder class="w-5 h-5 text-muted-foreground" />
            {{ project.title }}
          </div>
        </SheetTitle>
      </SheetHeader>
      <SheetBody class="p-0">
        <div class="px-4 py-4 bg-background sticky top-0 z-10">
          <div class="flex items-center gap-2 w-full">
            <div class="flex items-center gap-3 w-full">
              <div class="relative min-w-[280px] flex-1">
                <LucideSearch
                  class="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
                <Input
                  placeholder="Search documents..."
                  v-model="searchQuery"
                  class="pl-9 h-9" />
              </div>
              <Select v-model="documentTypeFilter">
                <SelectTrigger class="w-[140px] h-9">
                  <SelectValue placeholder="All Types" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All types</SelectItem>
                  <SelectItem value="seo-brief">SEO Briefs</SelectItem>
                  <SelectItem value="keyword-analysis">
                    Keyword Analysis
                  </SelectItem>
                  <SelectItem value="competitor-analysis">
                    Competitor Analysis
                  </SelectItem>
                  <SelectItem value="content-optimizer">
                    Content Optimizer
                  </SelectItem>
                  <SelectItem value="content-generation">
                    Content Generation
                  </SelectItem>
                </SelectContent>
              </Select>
              <Select v-model="documentStatusFilter">
                <SelectTrigger class="w-[140px] h-9">
                  <SelectValue placeholder="All Statuses" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All Statuses</SelectItem>
                  <SelectItem value="completed">Completed</SelectItem>
                  <SelectItem value="in-progress">In Progress</SelectItem>
                  <SelectItem value="draft">Draft</SelectItem>
                </SelectContent>
              </Select>
            </div>
          </div>
        </div>
        <div class="flex items-center gap-2">
          <ProjectDocumentDataTable :project-id="project.id" />
        </div>
      </SheetBody>
    </SheetContent>
  </Sheet>
</template>

<script setup lang="ts">
import { LucideFolder, LucideSearch } from 'lucide-vue-next'

const props = defineProps<{
  project: Project
}>()

const searchQuery = ref('')
const documentTypeFilter = ref('all')
const documentStatusFilter = ref('all')

watch(
  () => props.project,
  (newVal: Project | null) => {
    if (newVal) {
      isOpen.value = true
    }
  }
)

const isOpen = ref(false)

const emit = defineEmits<{
  (e: 'close'): void
}>()

const onClose = () => {
  isOpen.value = false
  nextTick(() => {
    emit('close')
  })
}
</script>

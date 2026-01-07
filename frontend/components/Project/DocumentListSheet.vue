<template>
  <Sheet
    :open="isOpen"
    @update:open="onClose">
    <SheetContent
      class="border-l w-[740px] sm:max-w-[740px] p-0 overflow-y-auto"
      v-if="project">
      <SheetHeader class="border-b px-4 py-3">
        <SheetTitle>
          <div class="flex items-center gap-2">
            <LucideFolder class="w-5 h-5 text-muted-foreground" />
            {{ project.title }}
          </div>
        </SheetTitle>
      </SheetHeader>
      <div class="p-0">
        <div class="flex items-center gap-2 w-full">
          <ProjectDocumentDataTable :project-id="project.id" />
        </div>
      </div>
    </SheetContent>
  </Sheet>
</template>

<script setup lang="ts">
import { LucideFolder, LucideSearch } from 'lucide-vue-next'

const props = defineProps<{
  project: Project | null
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

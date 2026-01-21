<template>
  <DropdownMenu>
    <DropdownMenuTrigger>
      <Button
        :variant="'outline'"
        class="h-8 gap-2 capitalize px-2"
        :class="currentStatusClass">
        <component
          :is="currentStatusIcon"
          :size="16" />
        {{ currentStatus }}
        <LucideChevronDown :size="16" />
      </Button>
    </DropdownMenuTrigger>
    <DropdownMenuContent>
      <DropdownMenuItem @select="statusChange('draft')">Draft</DropdownMenuItem>
      <DropdownMenuItem @select="statusChange('completed')">
        Completed
      </DropdownMenuItem>
    </DropdownMenuContent>
  </DropdownMenu>
</template>

<script setup lang="ts">
import {
  LucideCheckCircle,
  LucideChevronDown,
  LucideCircleDotDashed
} from 'lucide-vue-next'

import { useContentStore } from '~/store/content'
import { useToast } from './ui/toast'
import { useSingleDocumentStore } from '~/store/singleDocument'

const { variant } = defineProps<{
  variant: 'brief' | 'content'
}>()

const STATUS_CLASSES = {
  draft: 'bg-yellow-50 text-yellow-700',
  completed: 'bg-green-50 text-emerald-700'
}
const { toast } = useToast()

const STATUS_ICONS = {
  draft: LucideCircleDotDashed,
  completed: LucideCheckCircle
}

const contentStore = useContentStore()
const singleDocumentStore = useSingleDocumentStore()

const currentStatus = computed(() =>
  variant === 'brief'
    ? singleDocumentStore.document?.status
    : contentStore.document?.status
)

const currentStatusClass = computed(
  () => STATUS_CLASSES[currentStatus.value] ?? ''
)

const currentStatusIcon = computed(
  () => STATUS_ICONS[currentStatus.value] ?? ''
)

const statusChange = async (status: string) => {
  const payload = {
    status
  }

  try {
    if (variant === 'brief') {
      await singleDocumentStore.updateDocument(payload)
    } else {
      await contentStore.updateDocument(payload)
    }

    toast({
      description: 'The document status changed',
      variant: 'success'
    })
  } catch (error) {
    toast({
      description: 'Error on status change',
      variant: 'destructive'
    })
  }
}
</script>

<template>
  <Dialog
    :open="isOpen"
    @update:open="toggleDialog">
    <DialogContent class="sm:max-w-[600px]">
      <form @submit="onSubmit">
        <DialogHeader>
          <DialogTitle class="text-xl">Rename Document</DialogTitle>
          <DialogDescription>
            Enter a new name for your document
          </DialogDescription>
        </DialogHeader>
        <div class="grid gap-4 py-4">
          <FormField
            v-slot="{ componentField }"
            name="title">
            <FormItem>
              <FormLabel>Document Name</FormLabel>
              <FormControl>
                <Input
                  type="text"
                  placeholder="Enter document name..."
                  aria-description="Name of the document"
                  v-bind="componentField" />
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>
        </div>
        <DialogFooter>
          <Button
            type="button"
            variant="outline"
            @click="toggleDialog">
            Cancel
          </Button>
          <Button
            type="submit"
            :disabled="!form.meta.value.valid">
            Rename
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import { useToast } from '@/components/ui/toast'
import { toTypedSchema } from '@vee-validate/zod'
import * as z from 'zod'
import { useForm } from 'vee-validate'

import { useProjectsStore } from '~/store/projects'
import type { ContentDocument } from '~/types/content'
import { DocumentService } from '~/services/documentService'

const isOpen = ref<boolean>(false)

const { toast } = useToast()

const props = defineProps<{
  document: Document | ContentDocument | null
  mode: 'seo_brief' | 'content_optimizer'
}>()

const emit = defineEmits<{
  (e: 'modal-closed'): void
  (e: 'updateDocument', payload: any): void
}>()

watch(
  () => props.document,
  (
    newVal: Document | ContentDocument | null,
    oldVal: Document | ContentDocument | null
  ) => {
    if (newVal) {
      isOpen.value = true
      form.setValues({
        title: newVal.title
      })
    }
  }
)

watch(isOpen, (newVal: boolean, oldVal: boolean) => {
  if (!newVal && oldVal) {
    emit('modal-closed')
  }
})

const formSchema = toTypedSchema(
  z.object({
    title: z.string().min(2)
  })
)

const form = useForm({
  validationSchema: formSchema
})

const onSubmit = form.handleSubmit(async (values) => {
  console.log('Form submit with values:', values)
  const payload = {
    title: values.title
  }
  emit('updateDocument', payload)
  isOpen.value = false
})

const toggleDialog = async () => {
  isOpen.value = !isOpen.value
}
</script>

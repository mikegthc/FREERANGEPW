<template>
  <Dialog
    :open="isOpen"
    @update:open="toggleDialog"
    v-if="
      (userData && userData.is_superuser) || documentStore.tenants.length > 0
    ">
    <DialogTrigger as-child>
      <Button type="button">Create Document</Button>
    </DialogTrigger>
    <DialogContent class="sm:max-w-[600px]">
      <form @submit="onSubmit">
        <DialogHeader>
          <DialogTitle class="text-xl">Create Document</DialogTitle>
          <DialogDescription>
            Please provide the URL and focus keyword for the new page you want
            to optimize.
          </DialogDescription>
        </DialogHeader>
        <DocumentCreateFormFields />
        <DialogFooter>
          <Button type="submit">
            Continue
            <LucideArrowRight />
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
  <p
    class="text-sm text-gray-500"
    v-else>
    Missing permission: you are not assigned to any team.
  </p>
</template>

<script setup lang="ts">
import { LucideArrowRight } from 'lucide-vue-next'
import { useToast } from '@/components/ui/toast'
import { toTypedSchema } from '@vee-validate/zod'
import * as z from 'zod'
import { useForm } from 'vee-validate'
import { useDocumentStore } from '~/store/document'
import { eventbus } from '~/utils/eventbus'
import { languages, countries, pageTypes } from '~/constants/general'

const documentStore = useDocumentStore()
const { createDocument, processDocument } = documentStore

const { data: userData } = await useFetch('/api/user-data')

const isOpen = ref<boolean>(false)

const { toast } = useToast()

const getDefaultTenantId = () => {
  const selectedTenant = documentStore.tenants.find(
    (tenant) => tenant.selected == true
  )
  return selectedTenant ? selectedTenant.id.toString() : undefined
}

const formSchema = toTypedSchema(
  z.object({
    url: z.string().min(2).url('This is not a valid url.'),
    focus_keyword: z.string().min(2),
    title: z.string().optional(),
    page_type: z.enum([...Object.keys(pageTypes)] as [string, ...string[]]),
    country: z.enum([
      ...Object.keys(countries).map((key) => key.toUpperCase())
    ] as [string, ...string[]]),
    language: z.enum([
      ...Object.keys(languages).map((key) => key.toUpperCase())
    ] as [string, ...string[]]),
    tenant_id: z.string().optional()
  })
)

const form = useForm({
  validationSchema: formSchema,
  initialValues: {
    tenant_id: getDefaultTenantId()
  }
})

const onSubmit = form.handleSubmit(async (values) => {
  isOpen.value = false
  try {
    if (!values.title) {
      values.title = values.focus_keyword
    }
    const data_id: number | null = await createDocument(values)
    if (data_id) {
      console.log(
        `[DEBUG] Document created with ID: ${data_id}, emitting event`
      )

      // Process the document automatically after creation
      await processDocument(data_id.toString())
      eventbus.emit('documentCreated', {
        document_id: data_id.toString(),
        tenant_id: values.tenant_id
      })
      /*
      toast({
        title: 'Page Added Successfully',
        description: 'The document has been created and processing has started.'
      })
        */
    } else {
      throw new Error('Failed to create document')
    }
  } catch (error) {
    console.error('Error creating document:', error)
    toast({
      title: 'Error Adding Page',
      description: 'Failed to create document',
      variant: 'destructive'
    })
  }
})

const toggleDialog = async () => {
  form.setFieldValue('tenant_id', getDefaultTenantId())
  isOpen.value = !isOpen.value

  const check = await fetch('/api/auth/token-valid')
  console.log(check.status)

  if (check.status === 401) {
    toast({
      description: `Your session is expired.`,
      variant: 'destructive'
    })
    navigateTo('/login')
  }
}
</script>

<style scoped></style>

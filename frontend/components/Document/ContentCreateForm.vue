<template>
  <Dialog
    :open="isOpen"
    @update:open="toggleDialog">
    <DialogTrigger as-child>
      <Button type="button">Create Document</Button>
    </DialogTrigger>
    <DialogContent class="sm:max-w-[600px]">
      <form
        @submit.prevent="onSubmitWithBrief"
        class="flex flex-col gap-8"
        v-if="step === 1">
        <DialogHeader>
          <DialogTitle class="text-xl">
            Create a Content Optimization Document
          </DialogTitle>
          <DialogDescription>
            Select the starting point for creating your content. You can base it
            on an existing SEO Brief or start from scratch.
          </DialogDescription>
        </DialogHeader>

        <RadioGroup
          class="flex flex-col items-start gap-4 self-stretch"
          v-model="selectedType">
          <div
            class="flex p-4 items-start gap-4 self-stretch rounded-lg border color-border color-bg cursor-pointer"
            :class="{
              'border-2 border-zinc-900': selectedType === 'with_brief'
            }"
            @click="selectType('with_brief')">
            <div class="flex justify-center items-center gap-2 pt-1">
              <RadioGroupItem
                id="with_brief"
                value="with_brief" />
            </div>
            <div>
              <div class="font-semibold">Start with SEO Brief</div>
              <p class="text-muted-foreground text-sm">
                Use an existing SEO Brief as a structured foundation to refine
                and improve your content strategy.
              </p>
              <div
                v-if="selectedType === 'with_brief'"
                class="mt-2">
                <DocumentContentCreateFormBriefSelect
                  v-model="selectedBriefID" />
              </div>
            </div>
          </div>
          <div
            class="flex p-4 items-start gap-4 self-stretch rounded-lg border color-border color-bg cursor-pointer"
            :class="{
              'border-2 border-zinc-900': selectedType === 'without_brief'
            }"
            @click="selectType('without_brief')">
            <div class="flex justify-center items-center gap-2 pt-1">
              <RadioGroupItem
                id="without_brief"
                value="without_brief" />
            </div>
            <div>
              <div class="font-semibold">Start without SEO Brief</div>
              <p class="text-muted-foreground text-sm">
                No SEO Brief selected. Keywords selection and placement will be
                AI generated and may require SEO approval before publishing
              </p>
            </div>
          </div>
        </RadioGroup>

        <DialogFooter class="self-stretch">
          <Button
            type="button"
            :variant="'secondary'"
            @click="isOpen = false">
            Cancel
          </Button>
          <Button
            type="submit"
            :disabled="!selectedBriefID && selectedType !== 'without_brief'">
            Continue
          </Button>
        </DialogFooter>
      </form>
      <form
        @submit="onSubmitWithoutBrief"
        class="flex flex-col gap-8"
        v-if="step === 2">
        <DialogHeader>
          <DialogTitle class="text-xl">
            Create a Content Optimization Document
          </DialogTitle>
          <DialogDescription>
            Select the starting point for creating your content. You can base it
            on an existing SEO Brief or start from scratch.
          </DialogDescription>
        </DialogHeader>
        <DocumentCreateFormFields />

        <DialogFooter class="self-stretch">
          <div class="flex justify-between items-center w-full">
            <div>
              <Button
                type="button"
                :variant="'outline'"
                @click="step = 1">
                Back
              </Button>
            </div>
            <div class="flex justify-end items-center gap-2">
              <Button
                type="button"
                :variant="'secondary'"
                @click="isOpen = false">
                Cancel
              </Button>
              <Button
                type="submit"
                :disabled="
                  !selectedBriefID && selectedType !== 'without_brief'
                ">
                Continue
              </Button>
            </div>
          </div>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import { useContentsStore } from '~/store/contents'
import { useToast } from '@/components/ui/toast'
import { DocumentService } from '~/services/documentService'
import { eventbus } from '~/utils/eventbus'
import { toTypedSchema } from '@vee-validate/zod'
import * as z from 'zod'
import { useForm } from 'vee-validate'
import { useDocumentStore } from '~/store/document'
import { languages, countries, pageTypes } from '~/constants/general'

const { toast } = useToast()
const emit = defineEmits(['documentCreated'])

const contentsDocumentStore = useContentsStore()
const documentStore = useDocumentStore()

const isOpen = ref<boolean>(false)
const step = ref<number>(1)
const selectedType = ref<string>('')
const selectType = (type: string) => {
  selectedBriefID.value = ''
  selectedType.value = type
}

const selectedBriefID = ref('')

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

const onSubmitWithBrief = async () => {
  if (selectedType.value === 'without_brief') {
    step.value = 2
    form.setFieldValue('tenant_id', getDefaultTenantId())
    return
  }
  const payload = {
    brief_id: selectedBriefID.value
  }

  try {
    const response = await DocumentService.addContentDocument(payload)

    // Start fake processing for content_optimizer
    if (response && response.id) {
      // Emit event to trigger fake processing
      eventbus.emit('contentDocumentCreated', {
        document_id: response.id.toString(),
        with_brief: selectedType.value === 'with_brief'
      })
    }

    contentsDocumentStore.fetchContentDocuments()
    /*
    toast({
      title: 'Page Added Successfully',
      description: 'The document has been created and processing has started.'
    })*/
    isOpen.value = false
  } catch (error: any) {
    console.error('Error creating document:', error)
    const errorMessage =
      error?.data?.detail ||
      error?.data?.message ||
      error?.message ||
      'Failed to create document'
    toast({
      title: 'Error Adding Page',
      description: errorMessage,
      variant: 'destructive'
    })
  }
}

const onSubmitWithoutBrief = form.handleSubmit(async (values) => {
  console.log('Form submit with values:', values)
  isOpen.value = false
  try {
    const payload = { brief: { ...values } }

    if (!payload.brief.title) {
      payload.brief.title = payload.brief.focus_keyword
      payload.brief.display = false
    }

    const response = await DocumentService.addContentDocument(payload)

    if (response && response.id) {
      contentsDocumentStore.fetchContentDocuments()
      // Emit event to trigger processing
      eventbus.emit('contentDocumentCreated', {
        document_id: response.id.toString(),
        with_brief: selectedType.value === 'with_brief'
      })
    }
  } catch (error) {
    console.error('Error creating document:', error)
    toast({
      title: 'Error Adding Page',
      description: 'Failed to create document',
      variant: 'destructive'
    })
  }
  // Handle form submission for step 2
  // You can add your logic here to create the document with the form values
})

const toggleDialog = () => {
  isOpen.value = !isOpen.value
  selectedType.value = ''
  selectedBriefID.value = ''
  step.value = 1
  form.resetForm()
}
</script>

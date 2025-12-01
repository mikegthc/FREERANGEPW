<template>
  <Dialog
    :open="isOpen"
    @update:open="toggleDialog">
    <DialogTrigger as-child>
      <Button type="button">Create Document</Button>
    </DialogTrigger>
    <DialogContent class="sm:max-w-[600px]">
      <form
        @submit.prevent="onSubmit"
        class="flex flex-col gap-8">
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
              <div>
                Use an existing SEO Brief as a structured foundation to refine
                and improve your content strategy.
              </div>
              <div
                v-if="selectedType === 'with_brief'"
                class="mt-2">
                <DocumentContentCreateFormBriefSelect
                  v-model="selectedBriefID" />
              </div>
            </div>
          </div>
          <div
            class="flex p-4 items-start gap-4 self-stretch rounded-lg border color-border color-bg cursor-not-allowed"
            :class="{
              'border-2 border-zinc-900': selectedType === 'without_brief'
            }">
            <div class="flex justify-center items-center gap-2 pt-1">
              <RadioGroupItem
                disabled
                id="without_brief"
                value="without_brief" />
            </div>
            <div>Start without SEO Brief</div>
          </div>
        </RadioGroup>

        <DialogFooter class="self-stretch">
          <Button
            type="button"
            :variant="'outline'"
            @click="isOpen = false">
            Cancel
          </Button>
          <Button
            type="submit"
            :disabled="!selectedBriefID">
            Continue
          </Button>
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

const { toast } = useToast()
const emit = defineEmits(['documentCreated'])

const { data: userData } = await useFetch('/api/user-data')
const contentsDocumentStore = useContentsStore()

const isOpen = ref<boolean>(false)

const selectedType = ref<string>('')
const selectType = (type: string) => {
  selectedType.value = type
}

const selectedBriefID = ref('')

const onSubmit = async () => {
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
        brief_id: selectedBriefID.value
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

const toggleDialog = () => {
  isOpen.value = !isOpen.value
}
</script>

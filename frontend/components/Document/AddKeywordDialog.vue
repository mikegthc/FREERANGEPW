<template>
  <Dialog
    :open="isOpen"
    @update:open="toggleDialog">
    <DialogTrigger as-child>
      <Button class="h-8">Add Keywords</Button>
    </DialogTrigger>
    <DialogContent class="sm:max-w-[40rem] gap-6">
      <DialogHeader>
        <DialogTitle class="mb-2">Add Keywords</DialogTitle>
        <DialogDescription>
          Enhance your keyword list by adding new relevant search terms. Enter
          one keyword per line in the field below.
        </DialogDescription>
      </DialogHeader>
      <template v-if="loading">
        <div class="flex items-center justify-center h-28">
          <LucideLoader2
            class="h-8 w-8 animate-spin"
            :size="24" />
        </div>
      </template>
      <template v-else>
        <div class="grid w-full gap-4 py-4">
          <Label for="keyword_add_input">Keywords</Label>
          <Textarea
            id="keyword_add_input"
            class="min-h-32"
            v-model="keywords"
            placeholder="(Add one keyword per line)&#10;Example:&#10;keyword a&#10;keyword b&#10;keyword c" />
        </div>
        <DialogFooter>
          <Button
            type="button"
            variant="secondary"
            @click="isOpen = false">
            Cancel
          </Button>
          <Button
            type="submit"
            :disabled="keywords === ''"
            @click="keywordSubmit">
            Continue
          </Button>
        </DialogFooter>
      </template>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import { useToast } from '@/components/ui/toast'
import { LucideLoader2 } from 'lucide-vue-next'

const { toast } = useToast()

const route = useRoute()
const document_id = route.params.id as string

const loading = ref<boolean>(false)

const isOpen = ref<boolean>(false)
const toggleDialog = () => {
  isOpen.value = !isOpen.value
}
const keywords = defineModel('keywords', { type: String, default: '' })

const keywordSubmit = async () => {
  const keywordsBody = keywords.value.split('\n')
  loading.value = true
  try {
    const data: any = await $fetch(`/api/documents/${document_id}/addKeyword`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: { keywords: keywordsBody }
    })
    toast({
      title: 'Keyword added succesfully. Please wait for page reload.'
    })
    isOpen.value = false
    setTimeout(() => {
      window.location.reload()
    }, 3000)
  } catch (error) {
    isSuggested.value = !isSuggested.value
    isOpen.value = false
    toastMessage = 'Server error'
    toast({
      variant: 'destructive',
      title: toastMessage
    })
  }
}
</script>

<template>
  <Dialog
    :open="isOpen"
    @update:open="toggleDialog">
    <DialogTrigger as-child>
      <Button
        class="h-8 px-3 py-3 gap-2"
        variant="ghost">
        <LucidePlus class="w-4 h-4" />
        Add Keywords
      </Button>
    </DialogTrigger>
    <DialogContent class="sm:max-w-[40rem] gap-6">
      <DialogHeader>
        <DialogTitle class="mb-2">Add Keywords</DialogTitle>
        <DialogDescription>
          Enhance your keyword list by adding new relevant search terms. Enter
          one keyword per line in the field below.
        </DialogDescription>
      </DialogHeader>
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
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import { LucidePlus } from 'lucide-vue-next'
import { useToast } from '../ui/toast'

const { toast } = useToast()

const emit = defineEmits(['keywordsToAdd'])

const props = defineProps<{
  briefId?: string | number
}>()

const isOpen = ref<boolean>(false)
const toggleDialog = () => {
  isOpen.value = !isOpen.value
}
const keywords = defineModel('keywords', { type: String, default: '' })

const keywordSubmit = () => {
  const keywordsBody = keywords.value
    .split('\n')
    .map((k) => k.trim())
    .filter((k) => k !== '')

  // validate each keyword to have no longer than 100 characters
  const invalidKeywords = keywordsBody.filter((k) => k.length > 255)
  if (invalidKeywords.length > 0) {
    toast({
      variant: 'destructive',
      title: `Keywords must be no longer than 255 characters: ${invalidKeywords.join(', ')}`
    })
    return
  }

  if (keywordsBody.length > 0) {
    emit('keywordsToAdd', keywordsBody)
    keywords.value = ''
    isOpen.value = false
  }
}
</script>

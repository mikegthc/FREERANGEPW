<template>
  <Dialog
    :open="isOpen"
    @update:open="toggleDialog">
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
        <div class="grid gap-4 py-4">
          <FormField
            v-slot="{ componentField }"
            name="title">
            <FormItem>
              <FormLabel>Document Name (Optional)</FormLabel>
              <FormControl>
                <Input
                  type="text"
                  placeholder="Leave empty to use keyword and language"
                  aria-description="Name of the document"
                  v-bind="componentField" />
              </FormControl>
              <FormDescription>
                If left empty, the document name will be generated from the
                focus keyword and language
              </FormDescription>
              <FormMessage />
            </FormItem>
          </FormField>
          <FormField
            v-slot="{ componentField }"
            name="focus_keyword">
            <FormItem>
              <FormLabel>Focus Keyword</FormLabel>
              <FormControl>
                <Input
                  type="text"
                  v-bind="componentField"
                  aria-description="Focus keyword of the page"
                  :aria-describedby="undefined" />
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>
          <FormField
            v-slot="{ componentField }"
            name="url">
            <FormItem>
              <FormLabel>What is the URL you want to optimize?</FormLabel>
              <FormControl>
                <Input
                  type="text"
                  placeholder="https://allianz.de/"
                  v-bind="componentField"
                  aria-description="URL of the page you want to optimize"
                  :aria-describedby="undefined" />
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>
          <FormField
            v-slot="{ componentField }"
            name="page_type">
            <FormItem>
              <FormLabel>Page Type</FormLabel>
              <FormControl>
                <Select
                  v-bind="componentField"
                  aria-description="Type of the page"
                  :aria-describedby="undefined">
                  <SelectTrigger>
                    <SelectValue placeholder="Select Page Type" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      <SelectItem value="advisory">Advisory</SelectItem>
                      <SelectItem value="product">Product</SelectItem>
                      <SelectItem value="blog">Blog</SelectItem>
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </FormControl>
              <FormMessage />
            </FormItem>
          </FormField>
          <div class="grid grid-cols-2 gap-6">
            <FormField
              v-slot="{ componentField }"
              name="country"
              aria-description="Country of the page"
              :aria-describedby="undefined">
              <FormItem>
                <FormLabel>Country</FormLabel>
                <FormControl>
                  <Select
                    v-bind="componentField"
                    aria-description="Country of the page"
                    :aria-describedby="undefined">
                    <SelectTrigger>
                      <SelectValue placeholder="Select Country" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectGroup>
                        <SelectItem value="DE">Germany</SelectItem>
                        <SelectItem value="CZ">Czech Republic</SelectItem>
                        <SelectItem value="AU">Australia</SelectItem>
                        <SelectItem value="IE">Ireland</SelectItem>
                        <SelectItem value="CH">Switzerland</SelectItem>
                      </SelectGroup>
                    </SelectContent>
                  </Select>
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>
            <FormField
              v-slot="{ componentField }"
              name="language">
              <FormItem>
                <FormLabel>Language</FormLabel>
                <FormControl>
                  <Select
                    v-bind="componentField"
                    aria-description="Language of the page"
                    :aria-describedby="undefined">
                    <SelectTrigger>
                      <SelectValue placeholder="Select Language" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectGroup>
                        <SelectItem value="DE">German</SelectItem>
                        <SelectItem value="EN">English</SelectItem>
                        <SelectItem value="CS">Czech</SelectItem>
                      </SelectGroup>
                    </SelectContent>
                  </Select>
                </FormControl>
                <FormMessage />
              </FormItem>
            </FormField>
          </div>
          <!-- Tenant Selection (only for superusers or users assigned to multiple tenants) -->
          <FormField
            v-if="tenants.length > 1"
            v-slot="{ componentField }"
            name="tenant_id">
            <FormItem>
                <FormLabel>Team</FormLabel>
                <FormControl>
                  <Select
                      v-bind="componentField"
                      aria-description="Team of the brief"
                      :aria-describedby="undefined">
                      <SelectTrigger>
                        <SelectValue placeholder="Select the team" />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectGroup>
                          <SelectItem 
                            v-for="tenant in tenants" 
                            :key="tenant.id" 
                            :value="tenant.id.toString()">
                            {{ tenant.name }}
                            ({{ tenant.domain }})
                          </SelectItem>
                        </SelectGroup>
                      </SelectContent>
                    </Select>
                </FormControl>
                <FormMessage />
            </FormItem>
          </FormField>
        </div>        
        <DialogFooter>
          <Button type="submit">
            Continue
            <LucideArrowRight />
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
</template>

<script setup lang="ts">
import { LucideArrowRight } from 'lucide-vue-next'
import { useToast } from '@/components/ui/toast'
import { toTypedSchema } from '@vee-validate/zod'
import * as z from 'zod'
import { useForm } from 'vee-validate'
import { useDocumentStore } from '~/store/document'
const runtimeConfig = useRuntimeConfig()

const emit = defineEmits(['documentCreated'])
const authToken = useCookie('auth_token')

const documentStore = useDocumentStore()
const { createDocument, processDocument } = documentStore

const url = `${runtimeConfig.public.API_URL}/documents`

const isOpen = ref<boolean>(false)
const tenants = ref<any[]>([])

const { toast } = useToast()

// Fetch tenants from API
async function fetchTenants() {
  try {
    const response = await fetch('/api/seo/tenant-users', {
      headers: {
        'Authorization': `Bearer ${authToken.value}`
      }
    })
    
    if (!response.ok) {
      throw new Error('Failed to fetch tenants')
    }
    
    const data = await response.json()
    tenants.value = data
  } catch (error) {
    console.error('Error fetching tenants:', error)
    toast({
      title: 'Error',
      description: 'Failed to load tenant data',
      variant: 'destructive'
    })
  }
}

const formSchema = toTypedSchema(
  z.object({
    url: z.string().min(2).url('This is not a valid url.').max(320),
    focus_keyword: z.string().min(2).max(50),
    title: z.string().optional(),
    page_type: z.enum(['product', 'advisory', 'blog']),
    country: z.enum(['DE', 'AU', 'CZ', 'IE', 'CH']),
    language: z.enum(['DE', 'EN', 'CS']),
    tenant_id: z.string().min(1, 'Tenant is required')
  })
)

const form = useForm({
  validationSchema: formSchema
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
      
      emit('documentCreated', data_id.toString())
      toast({
        title: 'Page Added Successfully',
        description: 'The document has been created and processing has started.'
      })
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

const toggleDialog = () => {
  if (!authToken.value) {
    toast({
      description: `Your session is expired.`,
      variant: 'destructive'
    })
    return navigateTo('/login')
  }
  
  if (isOpen.value === false) {
    // Fetch tenants when opening the dialog
    fetchTenants()
  }
  
  isOpen.value = !isOpen.value
}
</script>

<style scoped></style>

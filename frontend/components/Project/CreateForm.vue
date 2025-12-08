<template>
  <Dialog
    :open="isOpen"
    @update:open="toggleDialog">
    <DialogTrigger as-child>
      <Button type="button">Create Project</Button>
    </DialogTrigger>
    <DialogContent class="sm:max-w-[600px]">
      <form @submit="onSubmit">
        <DialogHeader>
          <DialogTitle class="text-xl">Create New Project</DialogTitle>
          <DialogDescription>
            Enter a name for your new project
          </DialogDescription>
        </DialogHeader>
        <div class="grid gap-4 py-4">
          <FormField
            v-slot="{ componentField }"
            name="title">
            <FormItem>
              <FormLabel>Project Name</FormLabel>
              <FormControl>
                <Input
                  type="text"
                  placeholder="Enter project name..."
                  aria-description="Name of the project"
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
          <Button type="submit">Create Project</Button>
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

import { eventbus } from '~/utils/eventbus'
import { useProjectsStore } from '~/store/projects'

const { createProject } = useProjectsStore()

const isOpen = ref<boolean>(false)

const { toast } = useToast()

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
  isOpen.value = false
  try {
    await createProject(values)

    toast({
      title: 'Project Added Successfully'
    })
  } catch (error) {
    console.error('Error creating project:', error)
    toast({
      title: 'Error Adding Project',
      description: 'Failed to create project',
      variant: 'destructive'
    })
  }
})

const toggleDialog = async () => {
  isOpen.value = !isOpen.value
}
</script>

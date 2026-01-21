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
          <DialogTitle class="text-xl">
            {{ project ? 'Rename Project' : 'Create New Project' }}
          </DialogTitle>
          <DialogDescription>
            {{
              project
                ? 'Enter a new name for your project'
                : 'Enter a name for your new project'
            }}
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
          <Button type="submit">
            {{ project ? 'Rename' : 'Create' }}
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

import { eventbus } from '~/utils/eventbus'
import { useProjectsStore } from '~/store/projects'

const { createProject, updateProject } = useProjectsStore()

const isOpen = ref<boolean>(false)

const { toast } = useToast()

const props = defineProps<{
  project: Project | null
}>()

const emit = defineEmits<{
  (e: 'modal-closed'): void
}>()

watch(
  () => props.project,
  (newVal: Project | null, oldVal: Project | null) => {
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
  isOpen.value = false
  try {
    if (props.project) {
      await updateProject(props.project.id, values)
    } else {
      await createProject(values)
    }

    toast({
      variant: 'success',
      title: props.project
        ? 'Project Updated Successfully'
        : 'Project Added Successfully'
    })
  } catch (error) {
    console.error('Error creating project:', error)
    if (props.project) {
      toast({
        title: 'Error Updating Project',
        description: 'Failed to update project',
        variant: 'destructive'
      })
    } else {
      toast({
        title: 'Error Adding Project',
        description: 'Failed to create project',
        variant: 'destructive'
      })
    }
  }
})

const toggleDialog = async () => {
  isOpen.value = !isOpen.value
}
</script>

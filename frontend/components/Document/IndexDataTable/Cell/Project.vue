<template>
  <Popover
    :open="isOpen"
    @update:open="isOpen = $event">
    <PopoverTrigger as-child>
      <button
        @click.stop=""
        class="flex items-center gap-1.5 px-2 py-1 -mx-2 -my-1 rounded-md text-muted-foreground hover:text-zinc-950 hover:bg-zinc-200 transition-colors cursor-pointer">
        <span
          class="truncate"
          :title="getProjectTitle(projectID)">
          {{ getProjectTitle(projectID) }}
        </span>
      </button>
    </PopoverTrigger>

    <PopoverContent
      class="w-[240px] p-0"
      align="start"
      @click.stop>
      <Command>
        <Input
          placeholder="Search projects..."
          class="h-9"
          v-model="searchQuery" />

        <CommandList>
          <CommandEmpty>No projects found.</CommandEmpty>

          <CommandGroup>
            <template v-if="isCreatingNew">
              <CommandItem
                value="create-new-project"
                class="p-0 hover:bg-transparent"
                @click.prevent>
                <div class="px-2 py-1.5 w-full">
                  <Input
                    v-model="newProjectName"
                    placeholder="Enter project name"
                    class="h-9 w-full"
                    autofocus
                    @keydown.stop.prevent.enter="handleConfirmCreateProject"
                    @keydown.stop.esc="handleCancelCreateProject"
                    @click.stop />
                </div>
              </CommandItem>
            </template>

            <template v-else>
              <CommandItem
                class="flex items-center gap-2"
                value="create-new-project"
                @select="handleCreateProject">
                <LucidePlus class="w-4 h-4" />
                <span>Create new project</span>
              </CommandItem>
            </template>
          </CommandGroup>

          <CommandSeparator />

          <CommandGroup>
            <CommandItem
              v-if="showDefaultOption"
              value="default-project"
              class="flex items-center gap-2"
              @select="handleSelectProject(null)">
              <LucideFolder class="w-4 h-4 text-muted-foreground" />
              <span class="flex-1">Default Project</span>

              <LucideCheck
                v-if="projectID === null"
                class="w-4 h-4 text-primary" />
            </CommandItem>
            <CommandItem
              v-for="project in projects as Project[]"
              :key="project.id"
              :value="project.id"
              class="flex items-center gap-2"
              @select="handleSelectProject(project.id)">
              <LucideFolder class="w-4 h-4 text-muted-foreground" />
              <span class="flex-1">{{ project.title }}</span>

              <LucideCheck
                v-if="projectID === project.id"
                class="w-4 h-4 text-primary" />
            </CommandItem>
          </CommandGroup>
        </CommandList>
      </Command>
    </PopoverContent>
  </Popover>
</template>

<script setup lang="ts">
import { LucideCheck, LucideFolder, LucidePlus } from 'lucide-vue-next'
import { DocumentService } from '~/services/documentService'
import { ProjectService } from '~/services/projectService'
import { useProjectsStore } from '~/store/projects'

const projectsStore = useProjectsStore()

const props = defineProps<{
  projectId?: number | null
  documentId?: string | null
  mode: 'seo_brief' | 'content_optimizer'
}>()

const projectID = ref<number | null>(props.projectId ?? null)
const isOpen = ref(false)
const searchQuery = ref('')
const isCreatingNew = ref(false)
const newProjectName = ref('')
const projects = ref<Project[]>([])
const showDefaultOption = computed(() => {
  const query = searchQuery.value?.trim().toLowerCase() ?? ''
  if (!query) return true
  return 'default project'.includes(query)
})

/*
const projects = computed(async () => {
  if (searchQuery.value && searchQuery.value !== '') {
    const filteredProjectsResponse = await ProjectService.fetchProjects({
      limit: 100,
      skip: 0,
      filters: {
        search: searchQuery.value
      }
    })
    return filteredProjectsResponse.items
  } else {
    return projectsStore.projects
  }
})*/

onMounted(async () => {
  projects.value = [...projectsStore.projects]
})

watch(searchQuery, async (newVal) => {
  if (newVal && newVal !== '') {
    const filteredProjectsResponse = await ProjectService.fetchProjects({
      limit: 100,
      skip: 0,
      search: newVal
    })

    projects.value = filteredProjectsResponse.items
  } else {
    projects.value = [...projectsStore.projects]
  }
})

const handleSelectProject = async (project_id: number | null) => {
  isOpen.value = false
  projectID.value = project_id
  if (props.documentId) {
    if (props.mode === 'seo_brief') {
      await DocumentService.updateDocument(props.documentId, {
        project_id: project_id
      })
    } else {
      await DocumentService.updateContentDocument(props.documentId, {
        project_id: project_id
      })
    }
  }
}

const handleCreateProject = () => {
  isCreatingNew.value = true
  newProjectName.value = ''
}

const handleConfirmCreateProject = async () => {
  const name = newProjectName.value.trim()
  if (!name) return

  const newProject = {
    title: name
  }

  const newProjectResponse = await ProjectService.createProject(newProject)

  if (newProjectResponse.id) {
    projectID.value = newProjectResponse.id
    handleSelectProject(newProjectResponse.id)
  }

  projectsStore.fetchProjects()
  isCreatingNew.value = false
  newProjectName.value = ''
  isOpen.value = false
}

const handleCancelCreateProject = () => {
  isCreatingNew.value = false
  newProjectName.value = ''
}

const getProjectTitle = (projectId?: number | null) => {
  if (!projectId) return 'Default Project'
  const project = projectsStore.projects.find(
    (project) => project.id === projectId
  )
  return project ? project.title : 'Default Project'
}
</script>

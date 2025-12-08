import { defineStore } from 'pinia'
import { useToast } from '~/components/ui/toast'
import { ProjectService } from '~/services/projectService'

export const useProjectsStore = defineStore('projects', () => {
  const { toast } = useToast()

  const projects = ref<Project[]>([])

  const projectsFilterParameters = ref({
    skip: 0,
    limit: 15,
    filters: {}
  })

  const paginationStatus = ref({
    total: 15
  })

  const isLoading = ref(false)
  const projectsFetched = ref(false)

  const fetchProjects = async ({
    pageIndex = 0,
    pageSize = 15,
    filters = {}
  }: {
    pageIndex?: number
    pageSize?: number
    filters?: Record<string, any>
  } = {}) => {
    isLoading.value = true
    const skip = pageIndex * pageSize
    const limit = pageSize

    projectsFilterParameters.value = {
      limit,
      skip,
      filters
    }

    try {
      const response = await ProjectService.fetchProjects({
        limit,
        skip,
        ...filters
      })

      const total = response.total
      paginationStatus.value.total = total

      projects.value = response.items
    } catch (error) {
      console.error('[DEBUG] Error fetching documents:', error)
      projects.value = []
    } finally {
      isLoading.value = false
      projectsFetched.value = true
    }
  }

  const createProject = async (project: { title: string }) => {
    try {
      console.log('[DEBUG] Sending POST request')
      const response = await ProjectService.createProject(project)

      projects.value.unshift(response)
    } catch (error) {
      console.error('[DEBUG] Error creating project:', error)
      throw error
    }
  }

  const updateProject = async (id: number, project: { title: string }) => {
    try {
      const response = await ProjectService.updateProject(id, project)
      projects.value = projects.value.map((p) =>
        p.id === id ? { ...p, title: project.title } : p
      )
    } catch (error) {
      console.error('[DEBUG] Error creating project:', error)
      throw error
    }
  }

  const deleteProject = async (id: string) => {
    try {
      const response = await ProjectService.deleteProject(id)
      projects.value = projects.value.filter((p) => p.id !== id)
      return true
    } catch (error) {
      console.error('[DEBUG] Error deleting project:', error)
      throw error
    }
  }

  return {
    projects,
    paginationStatus,
    isLoading,
    projectsFetched,
    projectsFilterParameters,
    fetchProjects,
    createProject,
    updateProject,
    deleteProject
  }
})

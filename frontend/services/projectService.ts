// ------------------------------------------------------------------------
// 📄 PROJECT
// ------------------------------------------------------------------------

const fetchProjects = (query: any) =>
  $fetch<ProjectsList>(`/api/projects`, { query })

const fetchProject = (id: string) => $fetch<Project>(`/api/projects/${id}`)

const createProject = (project: { title: string }) =>
  $fetch<Project>(`/api/projects`, {
    method: 'POST',
    body: project
  })

const updateProject = (id: number, project: { title: string }) =>
  $fetch<Project>(`/api/projects/${id}`, {
    method: 'PUT',
    body: project
  })

const deleteProject = (id: number) =>
  $fetch<Project>(`/api/projects/${id}`, {
    method: 'DELETE'
  })

export const ProjectService = {
  fetchProjects,
  fetchProject,
  createProject,
  updateProject,
  deleteProject
}

// ~/services/documentService.ts

import type {
  ContentBlock,
  ContentDocument,
  ContentDocumentList,
  ContentMetadata,
  SharedDocument
} from '~/types/content'
import type { Document, DocumentList } from '~/types/document'
import type { DocumentMetadata } from '~/types/metadata'
import type { StreamingEvents } from '~/utils/streaming'

// ------------------------------------------------------------------------
// 📄 DOCUMENT
// ------------------------------------------------------------------------

const fetchProjects = (query: any) =>
  $fetch<ProjectsList>(`/api/projects`, { query })

const fetchProject = (id: string) => $fetch<Project>(`/api/projects/${id}`)

const createProject = (project: { title: string }) =>
  $fetch<Project>(`/api/projects`, {
    method: 'POST',
    body: project
  })

const updateProject = (id: string, project: { title: string }) =>
  $fetch<Project>(`/api/projects/${id}`, {
    method: 'PUT',
    body: project
  })

const deleteProject = (id: string) =>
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

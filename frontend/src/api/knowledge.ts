import http from './http'

import type {
  KnowledgeDocument,
  KnowledgeFilePayload,
  KnowledgeListParams,
  KnowledgeTextPayload,
  PageData,
} from '@/types'

export const knowledgeApi = {
  list: (params: KnowledgeListParams = {}) =>
    http.get<never, PageData<KnowledgeDocument>>('/knowledge', { params }),
  get: (id: number) =>
    http.get<never, KnowledgeDocument>(`/knowledge/${id}`),
  createText: (payload: KnowledgeTextPayload) =>
    http.post<never, KnowledgeDocument>('/knowledge/text', payload),
  uploadFile: (payload: KnowledgeFilePayload) => {
    const form = new FormData()
    form.append('title', payload.title)
    form.append('category', payload.category)
    form.append('file', payload.file)
    if (payload.source) form.append('source', payload.source)
    if (payload.version) form.append('version', payload.version)
    if (payload.author) form.append('author', payload.author)
    return http.post<never, KnowledgeDocument>('/knowledge/file', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 180_000,
    })
  },
  remove: (id: number) =>
    http.delete<never, { id: number; deleted: boolean }>(`/knowledge/${id}`),
  reindex: (id: number) =>
    http.post<never, KnowledgeDocument>(`/knowledge/${id}/reindex`, undefined, {
      timeout: 180_000,
    }),
}

import http from './http'

import type {
  AnalysisStart,
  AnalysisTask,
  PageData,
  Ticket,
  TicketCreatePayload,
  TicketDetail,
  TicketListParams,
  TicketStatus,
  TicketUpdatePayload,
} from '@/types'

export const ticketsApi = {
  list: (params: TicketListParams = {}) =>
    http.get<never, PageData<Ticket>>('/tickets', { params }),
  get: (id: number) => http.get<never, TicketDetail>(`/tickets/${id}`),
  create: (payload: TicketCreatePayload) =>
    http.post<never, Ticket>('/tickets', payload),
  update: (id: number, payload: TicketUpdatePayload) =>
    http.put<never, Ticket>(`/tickets/${id}`, payload),
  changeStatus: (id: number, status: TicketStatus, solution?: string) =>
    http.patch<never, Ticket>(`/tickets/${id}/status`, {
      status,
      ...(solution ? { solution } : {}),
    }),
  close: (id: number) => http.patch<never, Ticket>(`/tickets/${id}/close`),
  remove: (id: number) =>
    http.patch<never, { id: number; deleted: boolean }>(`/tickets/${id}/delete`),
  analyze: (id: number) =>
    http.post<never, AnalysisStart>(`/tickets/${id}/analyze`),
  getAnalysis: (id: number, taskId?: string) =>
    http.get<never, AnalysisTask>(`/tickets/${id}/analysis`, {
      params: taskId ? { task_id: taskId } : {},
    }),
}

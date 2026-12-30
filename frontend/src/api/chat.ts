import http, { ApiError, apiUrl, handleUnauthorized } from './http'

import type {
  ChatMessageRecord,
  Conversation,
  PageData,
} from '@/types'
import { storage } from '@/utils/storage'

export type SseEventName =
  | 'tool_call'
  | 'tool_result'
  | 'sources'
  | 'token'
  | 'error'
  | 'done'

export type SseEventHandler = (event: SseEventName, data: Record<string, unknown>) => void

function parseSseFrame(frame: string): { event: string; data: unknown } | null {
  let event = 'message'
  const dataLines: string[] = []
  for (const rawLine of frame.split('\n')) {
    const line = rawLine.replace(/\r$/, '')
    if (!line || line.startsWith(':')) continue
    if (line.startsWith('event:')) {
      event = line.slice(6).trim()
    } else if (line.startsWith('data:')) {
      dataLines.push(line.slice(5).trimStart())
    }
  }
  if (!dataLines.length) return null
  try {
    return { event, data: JSON.parse(dataLines.join('\n')) }
  } catch {
    return null
  }
}

export const chatApi = {
  listSessions: (page = 1, pageSize = 50) =>
    http.get<never, PageData<Conversation>>('/chat/sessions', {
      params: { page, page_size: pageSize },
    }),
  createSession: (payload: { title?: string; ticket_id?: number }) =>
    http.post<never, Conversation>('/chat/sessions', payload),
  deleteSession: (id: number) =>
    http.delete<never, { id: number; deleted: boolean }>(`/chat/sessions/${id}`),
  listMessages: (id: number, page = 1, pageSize = 100) =>
    http.get<never, PageData<ChatMessageRecord>>(
      `/chat/sessions/${id}/messages`,
      { params: { page, page_size: pageSize } },
    ),
  async allMessages(id: number): Promise<ChatMessageRecord[]> {
    const first = await chatApi.listMessages(id, 1, 100)
    const pages = Math.ceil(first.total / first.page_size)
    if (pages <= 1) return first.list
    const rest = await Promise.all(
      Array.from({ length: pages - 1 }, (_, index) =>
        chatApi.listMessages(id, index + 2, 100),
      ),
    )
    return [...first.list, ...rest.flatMap((item) => item.list)]
  },
  async stream(
    id: number,
    content: string,
    onEvent: SseEventHandler,
    signal?: AbortSignal,
  ): Promise<void> {
    const token = storage.getToken()
    let response: Response
    try {
      response = await fetch(apiUrl(`/api/chat/sessions/${id}/stream`), {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'text/event-stream',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({ content }),
        signal,
      })
    } catch (error) {
      if (signal?.aborted) throw error
      throw new ApiError(0, '无法连接 AI 服务，请检查网络或后端服务')
    }

    const contentType = response.headers.get('content-type') || ''
    if (!response.ok || !contentType.includes('text/event-stream')) {
      let rawText = ''
      try {
        rawText = await response.text()
      } catch {
        // Keep the HTTP status as the fallback error.
      }
      let code = response.status === 401 ? 2001 : response.status === 403 ? 2003 : 0
      let message = ''
      try {
        const body = JSON.parse(rawText) as { code?: number; message?: string; detail?: string }
        if (typeof body.code === 'number') code = body.code
        message = body.message || body.detail || ''
      } catch {
        message = rawText
      }
      if (response.status === 401 || code === 2002 || code === 2005) {
        handleUnauthorized()
      }
      throw new ApiError(
        code,
        message || `对话请求失败（HTTP ${response.status}）`,
        response.status,
      )
    }
    if (!response.body) {
      throw new ApiError(0, '浏览器不支持流式响应，请更换现代浏览器')
    }

    const reader = response.body.getReader()
    const decoder = new TextDecoder('utf-8')
    let buffer = ''
    const dispatchFrame = (frame: string) => {
      const parsed = parseSseFrame(frame)
      if (!parsed) return
      onEvent(parsed.event as SseEventName, parsed.data as Record<string, unknown>)
    }
    try {
      while (true) {
        const { value, done } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n')
        const frames = buffer.split('\n\n')
        buffer = frames.pop() ?? ''
        frames.forEach(dispatchFrame)
      }
      buffer += decoder.decode()
      if (buffer.trim()) dispatchFrame(buffer)
    } finally {
      reader.releaseLock()
    }
  },
}

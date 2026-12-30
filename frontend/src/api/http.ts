import axios, { AxiosError, type InternalAxiosRequestConfig } from 'axios'

import type { ApiResponse } from '@/types'
import { storage } from '@/utils/storage'

export class ApiError extends Error {
  code: number
  status?: number

  constructor(code: number, message: string, status?: number) {
    super(message)
    this.name = 'ApiError'
    this.code = code
    this.status = status
  }
}

export const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '')

export function apiUrl(path: string): string {
  return `${API_BASE}${path}`
}

let unauthorizedHandler: (() => void) | null = null
let handlingUnauthorized = false

export function setUnauthorizedHandler(handler: () => void): void {
  unauthorizedHandler = handler
}

export function handleUnauthorized(): void {
  storage.setToken(null)
  if (handlingUnauthorized) return
  handlingUnauthorized = true
  window.setTimeout(() => {
    handlingUnauthorized = false
  }, 1500)
  if (unauthorizedHandler) {
    unauthorizedHandler()
  } else if (!window.location.pathname.startsWith('/login')) {
    window.location.replace('/login?expired=1')
  }
}

function messageFromDetail(detail: unknown): string {
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    return detail
      .map((item) => {
        if (item && typeof item === 'object' && 'msg' in item) {
          return String((item as { msg: unknown }).msg)
        }
        return String(item)
      })
      .join('；')
  }
  return ''
}

const http = axios.create({
  baseURL: `${API_BASE}/api`,
  timeout: 60_000,
  headers: { 'Content-Type': 'application/json' },
})

http.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  const token = storage.getToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

http.interceptors.response.use(
  (response) => {
    const body = response.data as ApiResponse<unknown>
    if (body && typeof body === 'object' && 'code' in body) {
      if (body.code === 0) return body.data as never
      throw new ApiError(body.code, body.message || '请求未成功', response.status)
    }
    return response.data as never
  },
  (error: AxiosError<Record<string, unknown>>) => {
    if (error.code === 'ERR_CANCELED') {
      return Promise.reject(new ApiError(-1, '请求已取消'))
    }
    const response = error.response
    const body = response?.data
    const status = response?.status
    const raw = body && typeof body === 'object' ? body : undefined
    const code =
      raw && typeof raw.code === 'number'
        ? raw.code
        : status === 401
          ? 2001
          : status === 403
            ? 2003
            : status === 404
              ? 3001
              : status && status >= 500
                ? 9000
                : 0
    const message =
      (raw && typeof raw.message === 'string' && raw.message) ||
      messageFromDetail(raw?.detail) ||
      (error.code === 'ECONNABORTED'
        ? '请求超时，请稍后重试'
        : status
          ? `请求失败（HTTP ${status}）`
          : '无法连接后端服务，请确认服务已启动')
    if (status === 401 || code === 2002 || code === 2005) {
      if (!window.location.pathname.startsWith('/login')) handleUnauthorized()
    }
    return Promise.reject(new ApiError(code, message, status))
  },
)

export default http

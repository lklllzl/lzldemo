import { ApiError } from '@/api/http'
import { ERROR_MESSAGE } from '@/utils/labels'

export function getErrorMessage(error: unknown, fallback = '操作失败，请稍后重试'): string {
  if (error instanceof ApiError) {
    return error.message || ERROR_MESSAGE[error.code] || fallback
  }
  if (error instanceof Error && error.message) return error.message
  return fallback
}

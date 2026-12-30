const DAY = 24 * 60 * 60 * 1000

/** Backend stores naive UTC datetimes; treat timezone-less ISO values as UTC. */
export function parseServerDate(value: string | null | undefined): Date | null {
  if (!value) return null
  const hasZone = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(value)
  const normalized = hasZone || !value.includes('T') ? value : `${value}Z`
  const date = new Date(normalized)
  return Number.isNaN(date.getTime()) ? null : date
}

function pad(value: number): string {
  return String(value).padStart(2, '0')
}

export function formatDate(value: string | null | undefined): string {
  const date = parseServerDate(value)
  if (!date) return '—'
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

export function formatDateTime(value: string | null | undefined): string {
  const date = parseServerDate(value)
  if (!date) return '—'
  return `${formatDate(value)} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

export function formatMonthDayTime(value: string | null | undefined): string {
  const date = parseServerDate(value)
  if (!date) return '—'
  return `${pad(date.getMonth() + 1)}月${pad(date.getDate())}日 ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

export function formatRelative(value: string | null | undefined): string {
  const date = parseServerDate(value)
  if (!date) return '—'
  const diff = Date.now() - date.getTime()
  if (diff < 0) return formatMonthDayTimeFromDate(date)
  if (diff < 60 * 1000) return '刚刚'
  if (diff < 60 * 60 * 1000) return `${Math.floor(diff / 60000)} 分钟前`
  if (diff < DAY) {
    const today = new Date()
    const sameDay = date.toDateString() === today.toDateString()
    if (sameDay) return `${Math.floor(diff / 3600000)} 小时前`
    return `昨天 ${pad(date.getHours())}:${pad(date.getMinutes())}`
  }
  if (diff < 7 * DAY) return `${Math.floor(diff / DAY)} 天前`
  return `${pad(date.getMonth() + 1)}月${pad(date.getDate())}日`
}

function formatMonthDayTimeFromDate(date: Date): string {
  return `${pad(date.getMonth() + 1)}月${pad(date.getDate())}日 ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

export function friendlyToday(): string {
  const now = new Date()
  const weekdays = ['星期日', '星期一', '星期二', '星期三', '星期四', '星期五', '星期六']
  return `${now.getFullYear()}年${now.getMonth() + 1}月${now.getDate()}日 · ${weekdays[now.getDay()]}`
}

export function greeting(): string {
  const hour = new Date().getHours()
  if (hour < 6) return '夜深了'
  if (hour < 12) return '上午好'
  if (hour < 14) return '中午好'
  if (hour < 18) return '下午好'
  return '晚上好'
}

export function formatDuration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return ''
  if (ms < 1000) return `${ms} ms`
  return `${(ms / 1000).toFixed(1)} s`
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

export function truncate(text: string, length = 30): string {
  if (text.length <= length) return text
  return `${text.slice(0, length).trim()}…`
}

export function compactNumber(value: number): string {
  if (value >= 10000) return `${(value / 10000).toFixed(1)}万`
  return String(value)
}

export function safeJsonPreview(value: unknown): string {
  if (value === null || value === undefined) return ''
  if (typeof value === 'string') return value
  try {
    return JSON.stringify(value, null, 2)
  } catch {
    return String(value)
  }
}

const TOKEN_KEY = 'aurora_ops_token'
const ACTIVE_SESSION_KEY = 'aurora_ops_active_session'

function safeGet(key: string): string | null {
  try {
    return window.localStorage.getItem(key)
  } catch {
    return null
  }
}

function safeSet(key: string, value: string | null): void {
  try {
    if (value === null) {
      window.localStorage.removeItem(key)
    } else {
      window.localStorage.setItem(key, value)
    }
  } catch {
    // Storage can be unavailable in private browsing modes; state still lives in memory.
  }
}

export const storage = {
  getToken: (): string => safeGet(TOKEN_KEY) ?? '',
  setToken: (token: string | null): void => safeSet(TOKEN_KEY, token),
  getActiveSessionId: (): number | null => {
    const raw = safeGet(ACTIVE_SESSION_KEY)
    const value = raw ? Number(raw) : NaN
    return Number.isInteger(value) && value > 0 ? value : null
  },
  setActiveSessionId: (id: number | null): void =>
    safeSet(ACTIVE_SESSION_KEY, id === null ? null : String(id)),
}

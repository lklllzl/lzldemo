import http from './http'

import type { LoginResult, UserMe } from '@/types'

export const authApi = {
  login: (username: string, password: string) =>
    http.post<never, LoginResult>('/auth/login', { username, password }),
  me: () => http.get<never, UserMe>('/auth/me'),
  logout: () => http.post<never, { logged_out: boolean }>('/auth/logout'),
  register: (username: string, password: string, role: 'admin' | 'user') =>
    http.post<never, UserMe>('/auth/register', { username, password, role }),
}

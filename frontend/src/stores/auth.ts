import { computed, ref } from 'vue'
import { defineStore } from 'pinia'

import { authApi } from '@/api/auth'
import type { UserMe } from '@/types'
import { storage } from '@/utils/storage'

export const useAuthStore = defineStore('auth', () => {
  const token = ref<string>(storage.getToken())
  const user = ref<UserMe | null>(null)
  const initialized = ref(false)
  let initializing: Promise<void> | null = null

  const isAuthenticated = computed(() => Boolean(token.value && user.value))
  const isAdmin = computed(
    () => Boolean(user.value?.roles.includes('admin') || user.value?.permissions.includes('user:manage')),
  )
  const displayName = computed(() => user.value?.username ?? '访客')
  const roleLabel = computed(() => {
    if (user.value?.roles.includes('admin')) return '系统管理员'
    if (user.value?.roles.includes('user')) return '运维成员'
    return '成员'
  })
  const initials = computed(() =>
    (user.value?.username ?? 'A').slice(0, 2).toUpperCase(),
  )

  function hasPerm(permission: string): boolean {
    return Boolean(user.value?.permissions.includes(permission))
  }

  function clearAuth(): void {
    token.value = ''
    user.value = null
    storage.setToken(null)
  }

  async function fetchMe(): Promise<UserMe> {
    const profile = await authApi.me()
    user.value = profile
    return profile
  }

  async function login(username: string, password: string): Promise<void> {
    const result = await authApi.login(username.trim(), password)
    token.value = result.access_token
    storage.setToken(result.access_token)
    try {
      await fetchMe()
    } catch (error) {
      clearAuth()
      throw error
    }
    initialized.value = true
  }

  async function initialize(): Promise<void> {
    if (initialized.value) return
    if (initializing) return initializing
    initializing = (async () => {
      try {
        if (token.value) await fetchMe()
        else user.value = null
      } catch {
        clearAuth()
      } finally {
        initialized.value = true
        initializing = null
      }
    })()
    return initializing
  }

  async function logout(): Promise<void> {
    try {
      if (token.value) await authApi.logout()
    } catch {
      // Local cleanup must still happen when the token has already expired.
    } finally {
      clearAuth()
    }
  }

  return {
    token,
    user,
    initialized,
    isAuthenticated,
    isAdmin,
    displayName,
    roleLabel,
    initials,
    hasPerm,
    login,
    initialize,
    fetchMe,
    logout,
    clearAuth,
    forceLogout: clearAuth,
  }
})

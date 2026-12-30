<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  ArrowDown,
  ArrowUp,
  BookOpenText,
  CheckCircle2,
  ChevronDown,
  CircleAlert,
  Copy,
  FileText,
  History,
  ListChecks,
  LoaderCircle,
  LockKeyhole,
  Mail,
  MessageSquareText,
  PanelLeftOpen,
  Plus,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  Square,
  Ticket as TicketIcon,
  Trash2,
  Wrench,
  X,
  XCircle,
} from 'lucide-vue-next'
import type { Component } from 'vue'

import { chatApi, type SseEventName } from '@/api/chat'
import { ticketsApi } from '@/api/tickets'
import MarkdownContent from '@/components/MarkdownContent.vue'
import { useAuthStore } from '@/stores/auth'
import type {
  AnalysisSource,
  ChatMessageRecord,
  ChatWarning,
  Conversation,
  Ticket,
  ToolCallRecord,
  ToolResultRecord,
} from '@/types'
import { getErrorMessage } from '@/utils/error'
import {
  formatDuration,
  formatMonthDayTime,
  formatRelative,
  safeJsonPreview,
  truncate,
} from '@/utils/format'
import {
  ERROR_MESSAGE,
  TOOL_LABEL,
} from '@/utils/labels'
import { storage } from '@/utils/storage'

interface UiTool {
  id: string
  name: string
  args?: Record<string, unknown>
  round?: number
  result?: ToolResultRecord
}

interface UiMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  status: 'completed' | 'failed' | 'partial' | 'streaming'
  errorCode?: number | null
  errorMessage?: string | null
  tools: UiTool[]
  sources: AnalysisSource[]
  warnings: ChatWarning[]
  tokenCount?: number | null
  latencyMs?: number | null
  createdAt?: string
  streaming?: boolean
}

interface Suggestion {
  icon: Component
  tone: string
  tag: string
  title: string
  prompt: string
}

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const sessions = ref<Conversation[]>([])
const sessionsTotal = ref(0)
const sessionsLoading = ref(true)
const sessionsError = ref('')
const sessionSearch = ref('')
const deletingId = ref<number | null>(null)
const sidebarOpen = ref(false)

const activeSessionId = ref<number | null>(storage.getActiveSessionId())
const messages = ref<UiMessage[]>([])
const messagesError = ref('')
const loadingMessages = ref(false)

const composer = ref('')
const composerEl = ref<HTMLTextAreaElement | null>(null)
const scrollEl = ref<HTMLElement | null>(null)
const sending = ref(false)
const streamingGlobal = ref(false)
const autoScroll = ref(true)
const isNearBottom = ref(true)

const pendingTicket = ref<Ticket | null>(null)
const pendingTicketId = ref<number | null>(null)
const linkedTicket = ref<Ticket | null>(null)

let activeAbort: AbortController | null = null
let streamSeq = 0
let scrollFrame: number | null = null
let disposed = false

const activeSession = computed(
  () => sessions.value.find((session) => session.id === activeSessionId.value) ?? null,
)
const isOwnSession = computed(
  () =>
    !activeSessionId.value ||
    (activeSession.value ? activeSession.value.user_id === auth.user?.id : false),
)
const filteredSessions = computed(() => {
  const term = sessionSearch.value.trim().toLowerCase()
  if (!term) return sessions.value
  return sessions.value.filter((session) =>
    `${session.title || '未命名会话'} #${session.id} 工单 ${session.ticket_id || ''}`
      .toLowerCase()
      .includes(term),
  )
})
const contextTicket = computed(() => pendingTicket.value ?? linkedTicket.value)
const canSubmit = computed(
  () =>
    Boolean(composer.value.trim()) &&
    !sending.value &&
    !streamingGlobal.value &&
    isOwnSession.value &&
    !loadingMessages.value,
)
const composerPlaceholder = computed(() => {
  if (!isOwnSession.value) return '仅会话所有者可继续发送消息'
  if (pendingTicket.value) return '描述你希望 AI 针对这张工单帮你分析什么…'
  return '描述你的运维问题，我会结合知识库与历史工单来回答…'
})

const suggestions: Suggestion[] = [
  {
    icon: ShieldCheck,
    tone: 'violet',
    tag: '远程接入',
    title: 'VPN 连不上，如何排查？',
    prompt: '公司 VPN 客户端连接超时，应该如何一步步排查？',
  },
  {
    icon: ListChecks,
    tone: 'sky',
    tag: '知识整理',
    title: '整理一份网络故障清单',
    prompt: '帮我整理一份公司常见网络故障的排查与处理清单。',
  },
  {
    icon: TicketIcon,
    tone: 'amber',
    tag: '工单进度',
    title: '查看我最近的工单',
    prompt: '帮我查询一下我最近提交的工单处理进度。',
  },
  {
    icon: Mail,
    tone: 'teal',
    tag: '应用软件',
    title: '邮箱登录失败怎么办？',
    prompt: '公司邮箱无法登录，可能有哪些原因，应该怎么处理？',
  },
]

function mapTools(
  calls: ToolCallRecord[] | null | undefined,
  results: ToolResultRecord[] | null | undefined,
): UiTool[] {
  const callList = Array.isArray(calls) ? calls : []
  const resultList = Array.isArray(results) ? results : []
  const used = new Set<number>()
  const tools: UiTool[] = []
  callList.forEach((call, index) => {
    let resultIndex = -1
    if (call.id) {
      resultIndex = resultList.findIndex((item, i) => !used.has(i) && item.id === call.id)
    }
    if (resultIndex < 0 && call.name) {
      resultIndex = resultList.findIndex(
        (item, i) => !used.has(i) && item.name === call.name,
      )
    }
    if (resultIndex < 0 && index < resultList.length && !used.has(index)) {
      resultIndex = index
    }
    const result = resultIndex >= 0 ? resultList[resultIndex] : undefined
    if (resultIndex >= 0) used.add(resultIndex)
    tools.push({
      id: call.id || `history-tool-${index}`,
      name: call.name || 'tool',
      args: call.args,
      round: call.round,
      result,
    })
  })
  resultList.forEach((result, index) => {
    if (used.has(index)) return
    tools.push({
      id: result.id || `history-result-${index}`,
      name: result.name || 'tool',
      result,
    })
  })
  return tools
}

function warningsFromTools(tools: UiTool[]): ChatWarning[] {
  return tools
    .filter((tool) => tool.result && tool.result.ok === false)
    .map((tool) => ({
      code: tool.result?.error_code || 5004,
      message: tool.result?.message || undefined,
    }))
}

function mapHistory(records: ChatMessageRecord[]): UiMessage[] {
  const list: UiMessage[] = []
  records.forEach((record) => {
    if (record.role === 'user') {
      list.push({
        id: `server-${record.id}`,
        role: 'user',
        content: record.content,
        status: 'completed',
        tools: [],
        sources: [],
        warnings: [],
        createdAt: record.created_at,
      })
    } else if (record.role === 'assistant') {
      const tools = mapTools(record.tool_calls_json, record.tool_results_json)
      list.push({
        id: `server-${record.id}`,
        role: 'assistant',
        content: record.content,
        status: record.status,
        errorCode: record.error_code,
        errorMessage: record.error_message,
        tools,
        sources: Array.isArray(record.sources_json) ? record.sources_json : [],
        warnings: warningsFromTools(tools),
        tokenCount: record.token_count,
        latencyMs: record.latency_ms,
        createdAt: record.created_at,
        streaming: false,
      })
    }
  })
  return list
}

function warningText(warning: ChatWarning | string | unknown): string {
  if (typeof warning === 'string') return warning
  if (warning && typeof warning === 'object') {
    const record = warning as Record<string, unknown>
    if (typeof record.message === 'string' && record.message) return record.message
    const code = Number(record.code)
    if (code && ERROR_MESSAGE[code]) return ERROR_MESSAGE[code]
    if (code) return `工具提示（错误码 ${code}）`
  }
  return '工具调用过程中出现提示，请留意回答的完整性。'
}

function toolLabel(name: string): string {
  return TOOL_LABEL[name] || name
}

function toolStatus(tool: UiTool): string {
  if (!tool.result) return '调用中…'
  if (tool.result.ok === false) {
    return tool.result.error_code ? `未成功 · ${tool.result.error_code}` : '未成功'
  }
  const parts = ['已完成']
  if (typeof tool.result.count === 'number') parts.push(`${tool.result.count} 条`)
  if (typeof tool.result.elapsed_ms === 'number') {
    parts.push(formatDuration(tool.result.elapsed_ms))
  }
  return parts.join(' · ')
}

function hasToolArgs(tool: UiTool): boolean {
  return Boolean(tool.args && Object.keys(tool.args).length)
}

function sourceIcon(source: AnalysisSource): Component {
  if (source.type === 'history_ticket') return History
  if (source.type === 'knowledge') return BookOpenText
  return FileText
}

function sourceTitle(source: AnalysisSource): string {
  return source.title || source.ticket_no || '未命名资料'
}

function sourceSubtitle(source: AnalysisSource): string {
  const parts: string[] = []
  if (source.type === 'history_ticket') {
    parts.push(source.ticket_no ? `历史工单 ${source.ticket_no}` : '历史工单')
  } else {
    parts.push(source.source || '知识库文档')
    if (source.document_id) parts.push(`文档 #${source.document_id}`)
  }
  if (typeof source.score === 'number') {
    parts.push(
      source.score >= 0 && source.score <= 1
        ? `相似度 ${(source.score * 100).toFixed(0)}%`
        : `匹配分 ${source.score}`,
    )
  }
  return parts.join(' · ')
}

function assistantFailed(message: UiMessage): boolean {
  return Boolean(message.errorMessage && !message.streaming && message.status !== 'completed')
}

function assistantFailureTitle(message: UiMessage): string {
  if (message.errorMessage === '已停止生成') return '已停止生成'
  if (message.status === 'partial') return '回答生成中断，内容可能不完整'
  return '未能生成完整回答'
}

function scrollToBottom(behavior: ScrollBehavior = 'auto'): void {
  void nextTick(() => {
    const el = scrollEl.value
    if (!el) return
    if (behavior === 'smooth') el.scrollTo({ top: el.scrollHeight, behavior })
    else el.scrollTop = el.scrollHeight
  })
}

function scheduleAutoScroll(): void {
  if (!autoScroll.value || scrollFrame !== null) return
  scrollFrame = window.requestAnimationFrame(() => {
    scrollFrame = null
    if (!autoScroll.value) return
    const el = scrollEl.value
    if (el) el.scrollTop = el.scrollHeight
  })
}

function onScroll(): void {
  const el = scrollEl.value
  if (!el) return
  const near = el.scrollHeight - el.scrollTop - el.clientHeight < 110
  autoScroll.value = near
  isNearBottom.value = near
}

function jumpToBottom(): void {
  autoScroll.value = true
  isNearBottom.value = true
  scrollToBottom('smooth')
}

function resizeComposer(): void {
  const el = composerEl.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 150)}px`
}

function onComposerKeydown(event: KeyboardEvent): void {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    void sendMessage()
  }
}

async function fetchSessions(silent = false): Promise<boolean> {
  if (!silent) {
    sessionsLoading.value = true
    sessionsError.value = ''
  }
  try {
    const result = await chatApi.listSessions(1, 100)
    sessions.value = result.list
    sessionsTotal.value = result.total
    return true
  } catch (error) {
    if (!silent) sessionsError.value = getErrorMessage(error, '会话列表加载失败')
    return false
  } finally {
    if (!silent) sessionsLoading.value = false
  }
}

function clearPendingContext(): void {
  pendingTicket.value = null
  pendingTicketId.value = null
  linkedTicket.value = null
}

function startNewChat(): void {
  if (streamingGlobal.value) stopStreaming(false)
  sidebarOpen.value = false
  activeSessionId.value = null
  storage.setActiveSessionId(null)
  messages.value = []
  messagesError.value = ''
  loadingMessages.value = false
  clearPendingContext()
  composer.value = ''
  autoScroll.value = true
  isNearBottom.value = true
  void nextTick(() => {
    resizeComposer()
    composerEl.value?.focus()
  })
}

async function openConversation(session: Conversation, force = false): Promise<void> {
  if (
    !force &&
    session.id === activeSessionId.value &&
    messages.value.length > 0 &&
    !messagesError.value
  ) {
    sidebarOpen.value = false
    return
  }
  if (streamingGlobal.value) stopStreaming(false)
  sidebarOpen.value = false
  activeSessionId.value = session.id
  storage.setActiveSessionId(session.id)
  pendingTicket.value = null
  pendingTicketId.value = null
  linkedTicket.value = null
  messages.value = []
  messagesError.value = ''
  loadingMessages.value = true
  autoScroll.value = true
  isNearBottom.value = true
  const id = session.id
  try {
    const records = await chatApi.allMessages(id)
    if (activeSessionId.value !== id) return
    messages.value = mapHistory(records)
    if (session.ticket_id) {
      try {
        const ticket = await ticketsApi.get(session.ticket_id)
        if (activeSessionId.value === id) linkedTicket.value = ticket
      } catch {
        // The linked ticket may have been removed; the conversation is still readable.
      }
    }
    await scrollToBottom()
  } catch (error) {
    if (activeSessionId.value === id) {
      messagesError.value = getErrorMessage(error, '消息记录加载失败，请稍后重试')
    }
  } finally {
    if (activeSessionId.value === id) loadingMessages.value = false
  }
}

function reloadActiveMessages(): void {
  if (activeSession.value) void openConversation(activeSession.value, true)
}

async function startTicketConversation(ticketId: number): Promise<void> {
  if (streamingGlobal.value) stopStreaming(false)
  let ticket: Ticket | null = null
  try {
    ticket = await ticketsApi.get(ticketId)
  } catch (error) {
    ElMessage.warning(getErrorMessage(error, '关联工单不存在或当前账号无权访问'))
    startNewChat()
    return
  }
  activeSessionId.value = null
  storage.setActiveSessionId(null)
  messages.value = []
  messagesError.value = ''
  loadingMessages.value = false
  sidebarOpen.value = false
  pendingTicket.value = ticket
  pendingTicketId.value = ticket.id
  linkedTicket.value = null
  composer.value = '请结合这张工单的情况，帮我分析可能原因，并给出下一步排查建议。'
  autoScroll.value = true
  isNearBottom.value = true
  await nextTick()
  resizeComposer()
  composerEl.value?.focus()
}

async function handleRouteQuery(): Promise<void> {
  const rawTicketId = route.query.ticketId
  if (typeof rawTicketId === 'string') {
    const id = Number(rawTicketId)
    if (Number.isInteger(id) && id > 0) {
      await startTicketConversation(id)
    } else {
      startNewChat()
    }
  } else if (route.query.new === '1') {
    startNewChat()
  }
  if (route.query.ticketId !== undefined || route.query.new !== undefined) {
    await router.replace({ path: '/assistant' })
  }
}

function stopStreaming(manual = true): void {
  const controller = activeAbort
  activeAbort = null
  streamSeq += 1
  streamingGlobal.value = false
  sending.value = false
  const running = [...messages.value]
    .reverse()
    .find((message) => message.role === 'assistant' && message.streaming)
  if (running) {
    running.streaming = false
    if (running.status === 'streaming' || !running.status) {
      running.status = running.content ? 'partial' : 'failed'
    }
    if (manual && !running.errorMessage) running.errorMessage = '已停止生成'
  }
  controller?.abort()
  if (manual) ElMessage.info('已停止生成')
}

function handleSseEvent(
  assistant: UiMessage,
  event: SseEventName,
  data: Record<string, unknown>,
  state: { done: boolean },
): void {
  if (event === 'token') {
    if (typeof data.content === 'string') {
      assistant.content += data.content
      scheduleAutoScroll()
    }
  } else if (event === 'tool_call') {
    const name = typeof data.name === 'string' ? data.name : 'tool'
    const id =
      typeof data.id === 'string' && data.id
        ? data.id
        : `tool-${assistant.tools.length + 1}`
    if (!assistant.tools.some((tool) => tool.id === id)) {
      assistant.tools.push({
        id,
        name,
        args:
          data.args && typeof data.args === 'object'
            ? (data.args as Record<string, unknown>)
            : undefined,
        round: typeof data.round === 'number' ? data.round : undefined,
      })
    }
    scheduleAutoScroll()
  } else if (event === 'tool_result') {
    const id = typeof data.id === 'string' ? data.id : ''
    const name = typeof data.name === 'string' ? data.name : ''
    let target = id ? assistant.tools.find((tool) => tool.id === id) : undefined
    if (!target && name) {
      target = [...assistant.tools].reverse().find((tool) => !tool.result && tool.name === name)
    }
    if (!target) {
      target = {
        id: id || `tool-${assistant.tools.length + 1}`,
        name: name || 'tool',
      }
      assistant.tools.push(target)
    }
    target.result = data as ToolResultRecord
    if (data.ok === false) {
      const code = Number(data.error_code) || 5004
      if (!assistant.warnings.some((warning) => warning.code === code)) {
        assistant.warnings.push({
          code,
          message: typeof data.message === 'string' ? data.message : undefined,
        })
      }
    }
    scheduleAutoScroll()
  } else if (event === 'sources') {
    if (Array.isArray(data.sources)) {
      assistant.sources = data.sources as AnalysisSource[]
    }
  } else if (event === 'error') {
    assistant.errorCode = typeof data.code === 'number' ? data.code : 0
    assistant.errorMessage =
      typeof data.message === 'string' && data.message
        ? data.message
        : '生成回答时出现错误，请稍后重试'
  } else if (event === 'done') {
    state.done = true
    const nextStatus = data.status
    assistant.status =
      nextStatus === 'completed' || nextStatus === 'partial' || nextStatus === 'failed'
        ? nextStatus
        : assistant.content
          ? 'completed'
          : 'failed'
    assistant.streaming = false
    if (Array.isArray(data.warnings)) {
      const warnings: ChatWarning[] = []
      ;(data.warnings as unknown[]).forEach((item) => {
        if (item && typeof item === 'object') {
          const record = item as Record<string, unknown>
          warnings.push({
            code: Number(record.code) || 0,
            message: typeof record.message === 'string' ? record.message : undefined,
          })
        }
      })
      assistant.warnings = warnings
    }
    scheduleAutoScroll()
  }
}

async function sendMessage(): Promise<void> {
  const content = composer.value.trim()
  if (!content || sending.value || streamingGlobal.value) return
  if (activeSession.value && !isOwnSession.value) {
    ElMessage.warning('仅会话所有者可继续发送消息')
    return
  }
  if (activeSessionId.value && !activeSession.value) {
    ElMessage.warning('会话信息尚未加载完成，请稍后再试')
    return
  }
  if (loadingMessages.value) return

  sending.value = true
  const runId = ++streamSeq
  const controller = new AbortController()
  activeAbort = controller
  let assistant: UiMessage | null = null
  let hadError = false

  try {
    if (!activeSessionId.value) {
      const payload: { title: string; ticket_id?: number } = {
        title: truncate(content.replace(/\s+/g, ' '), 28),
      }
      const attachTicketId = pendingTicketId.value
      if (attachTicketId) payload.ticket_id = attachTicketId
      const created = await chatApi.createSession(payload)
      sessions.value = [created, ...sessions.value.filter((item) => item.id !== created.id)]
      sessionsTotal.value += 1
      activeSessionId.value = created.id
      storage.setActiveSessionId(created.id)
      if (pendingTicket.value) {
        linkedTicket.value = pendingTicket.value
        pendingTicket.value = null
        pendingTicketId.value = null
      }
    }

    const sessionId = activeSessionId.value
    if (!sessionId) throw new Error('未能创建会话')
    const now = new Date().toISOString()
    const userMessage: UiMessage = {
      id: `local-user-${Date.now()}`,
      role: 'user',
      content,
      status: 'completed',
      tools: [],
      sources: [],
      warnings: [],
      createdAt: now,
    }
    const assistantMessage: UiMessage = {
      id: `local-assistant-${Date.now()}`,
      role: 'assistant',
      content: '',
      status: 'streaming',
      tools: [],
      sources: [],
      warnings: [],
      createdAt: now,
      streaming: true,
    }
    assistant = assistantMessage
    messages.value.push(userMessage, assistantMessage)
    composer.value = ''
    autoScroll.value = true
    isNearBottom.value = true
    await nextTick()
    resizeComposer()
    scrollToBottom()
    streamingGlobal.value = true

    const state = { done: false }
    await chatApi.stream(
      sessionId,
      content,
      (event, data) => {
        if (runId !== streamSeq) return
        if (assistant) handleSseEvent(assistant, event, data, state)
      },
      controller.signal,
    )
    if (runId === streamSeq && assistant && !state.done && assistant.streaming) {
      assistant.streaming = false
      assistant.status = assistant.content ? 'partial' : 'failed'
      assistant.errorMessage = '连接意外中断，回答可能不完整'
    }
  } catch (error) {
    hadError = true
    if (runId === streamSeq) {
      if (controller.signal.aborted) {
        if (assistant) {
          assistant.streaming = false
          assistant.status = assistant.content ? 'partial' : 'failed'
          if (!assistant.errorMessage) assistant.errorMessage = '已停止生成'
        }
      } else {
        const message = getErrorMessage(error, 'AI 服务暂时不可用，请稍后重试')
        if (assistant) {
          assistant.streaming = false
          assistant.status = assistant.content ? 'partial' : 'failed'
          assistant.errorMessage = message
        } else {
          ElMessage.error(message)
        }
      }
    }
  } finally {
    if (activeAbort === controller) activeAbort = null
    if (assistant) assistant.streaming = false
    if (runId === streamSeq) {
      streamingGlobal.value = false
      sending.value = false
      if (hadError && assistant?.errorMessage === '已停止生成') {
        ElMessage.info('已停止生成')
      }
      if (!disposed) void fetchSessions(true)
    }
  }
}

async function deleteSession(session: Conversation): Promise<void> {
  if (session.user_id !== auth.user?.id || deletingId.value) return
  if (session.id === activeSessionId.value && streamingGlobal.value) {
    ElMessage.info('请先停止当前回答，再删除该会话')
    return
  }
  try {
    await ElMessageBox.confirm(
      `确认删除会话「${session.title || '未命名会话'}」吗？会话中的所有消息都会被永久删除。`,
      '删除会话',
      {
        confirmButtonText: '确认删除',
        cancelButtonText: '取消',
        type: 'warning',
        confirmButtonClass: 'el-button--danger',
      },
    )
  } catch {
    return
  }
  deletingId.value = session.id
  try {
    await chatApi.deleteSession(session.id)
    ElMessage.success('会话已删除')
    sessions.value = sessions.value.filter((item) => item.id !== session.id)
    sessionsTotal.value = Math.max(0, sessionsTotal.value - 1)
    if (session.id === activeSessionId.value) {
      startNewChat()
    }
    void fetchSessions(true)
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '删除会话失败'))
  } finally {
    deletingId.value = null
  }
}

async function useSuggestion(suggestion: Suggestion): Promise<void> {
  if (sending.value || streamingGlobal.value || loadingMessages.value) return
  if (!isOwnSession.value) return
  composer.value = suggestion.prompt
  await nextTick()
  resizeComposer()
  await sendMessage()
}

async function copyAnswer(message: UiMessage): Promise<void> {
  if (!message.content) return
  try {
    await navigator.clipboard.writeText(message.content)
    ElMessage.success('回答已复制')
  } catch {
    ElMessage.warning('复制失败，请手动选择文本')
  }
}

watch(composer, () => {
  void nextTick(() => resizeComposer())
})

watch(
  () => route.query,
  () => {
    void handleRouteQuery()
  },
)

onMounted(async () => {
  const ok = await fetchSessions(false)
  if (route.query.ticketId !== undefined || route.query.new !== undefined) {
    await handleRouteQuery()
    return
  }
  if (ok && activeSessionId.value) {
    const session = sessions.value.find((item) => item.id === activeSessionId.value)
    if (session) await openConversation(session, true)
    else {
      activeSessionId.value = null
      storage.setActiveSessionId(null)
      messages.value = []
    }
  }
})

onBeforeUnmount(() => {
  disposed = true
  streamSeq += 1
  activeAbort?.abort()
  activeAbort = null
  if (scrollFrame !== null) {
    window.cancelAnimationFrame(scrollFrame)
    scrollFrame = null
  }
})
</script>

<template>
  <div class="assistant-page">
    <div class="chat-shell">
      <div
        v-if="sidebarOpen"
        class="sidebar-scrim"
        @click="sidebarOpen = false"
      />

      <aside class="chat-sidebar" :class="{ open: sidebarOpen }">
        <div class="sidebar-head">
          <div>
            <span class="eyebrow">CONVERSATIONS</span>
            <h2>我的会话</h2>
          </div>
          <button
            type="button"
            class="sidebar-new"
            aria-label="开启新对话"
            @click="startNewChat"
          >
            <Plus />
          </button>
        </div>

        <div v-if="sessions.length > 0" class="sidebar-search">
          <Search />
          <input
            v-model="sessionSearch"
            type="search"
            placeholder="搜索历史会话…"
            aria-label="搜索历史会话"
          />
          <button
            v-if="sessionSearch"
            type="button"
            class="icon-btn"
            aria-label="清空搜索"
            @click="sessionSearch = ''"
          >
            <X />
          </button>
        </div>

        <div class="session-list-head">
          <span>历史记录</span>
          <em v-if="!sessionsLoading" class="num">{{ sessionsTotal }}</em>
        </div>

        <div class="session-list">
          <template v-if="sessionsLoading">
            <div v-for="n in 4" :key="n" class="session-skeleton">
              <div class="skeleton" style="width: 30px; height: 30px; border-radius: 10px" />
              <div class="session-skeleton-lines">
                <div class="skeleton" style="width: 82%; height: 11px" />
                <div class="skeleton" style="width: 48%; height: 9px; margin-top: 7px" />
              </div>
            </div>
          </template>

          <div v-else-if="sessionsError" class="session-error">
            <CircleAlert />
            <p>{{ sessionsError }}</p>
            <button type="button" class="btn btn-sm btn-outline" @click="fetchSessions(false)">
              <RefreshCw />
              重试
            </button>
          </div>

          <template v-else-if="filteredSessions.length">
            <div
              v-for="session in filteredSessions"
              :key="session.id"
              class="session-item"
              :class="{ active: session.id === activeSessionId }"
              role="button"
              tabindex="0"
              :aria-label="`打开会话 ${session.title || '未命名会话'}`"
              @click="openConversation(session)"
              @keydown.enter.self="openConversation(session)"
            >
              <span class="session-icon"><MessageSquareText /></span>
              <span class="session-copy">
                <strong>{{ session.title || '未命名会话' }}</strong>
                <small>
                  <span v-if="session.user_id !== auth.user?.id" class="other-member">
                    其他成员
                  </span>
                  <span v-else-if="session.ticket_id" class="linked-tag">
                    <TicketIcon /> 工单
                  </span>
                  {{ formatRelative(session.updated_at) }}
                </small>
              </span>
              <button
                v-if="session.user_id === auth.user?.id"
                type="button"
                class="session-delete"
                aria-label="删除会话"
                :disabled="deletingId === session.id"
                @click.stop="deleteSession(session)"
              >
                <LoaderCircle v-if="deletingId === session.id" class="spinning" />
                <Trash2 v-else />
              </button>
            </div>
          </template>

          <div v-else class="session-empty">
            <span class="session-empty-icon">
              <component :is="sessionSearch ? Search : MessageSquareText" />
            </span>
            <strong>{{ sessionSearch ? '没有匹配的会话' : '还没有历史会话' }}</strong>
            <p v-if="sessionSearch">试试其他关键词，或清空搜索查看全部。</p>
            <p v-else>点击上方「+」开始第一次对话，记录会自动保存。</p>
          </div>
        </div>

        <div class="sidebar-foot">
          <span><Sparkles /> 历史消息会自动保存并同步</span>
        </div>
      </aside>

      <section class="chat-main">
        <header class="chat-header">
          <button
            type="button"
            class="icon-btn sidebar-toggle"
            aria-label="打开会话列表"
            @click="sidebarOpen = true"
          >
            <PanelLeftOpen />
          </button>
          <div class="chat-heading">
            <span class="chat-avatar">
              <Sparkles />
              <i />
            </span>
            <div class="chat-heading-copy">
              <h1>{{ activeSession?.title || '新对话' }}</h1>
              <p v-if="activeSession">
                <template v-if="linkedTicket">关联工单 {{ linkedTicket.ticket_no }} · </template>
                历史记录已同步
              </p>
              <p v-else>知识库增强 · 可调用 3 个工具 · 实时响应</p>
            </div>
          </div>
          <div class="chat-header-right">
            <span v-if="linkedTicket" class="header-ticket">
              <TicketIcon />
              {{ linkedTicket.ticket_no }}
            </span>
            <span class="sse-chip"><i /> SSE 实时响应</span>
          </div>
        </header>

        <div v-if="!isOwnSession" class="readonly-banner">
          <LockKeyhole />
          正在查看其他成员的会话，仅支持阅读与复制，无法继续发送消息。
        </div>

        <div ref="scrollEl" class="chat-scroll" @scroll.passive="onScroll">
          <div v-if="loadingMessages" class="messages-loading">
            <div v-for="n in 2" :key="n" class="message-loading-row" :class="{ user: n === 2 }">
              <div class="skeleton" style="width: 32px; height: 32px; border-radius: 11px" />
              <div class="message-loading-bubble">
                <div class="skeleton" style="width: 88%; height: 11px" />
                <div class="skeleton" style="width: 64%; height: 11px; margin-top: 8px" />
              </div>
            </div>
          </div>

          <template v-else>
            <div v-if="messagesError" class="messages-error">
              <span class="messages-error-icon"><CircleAlert /></span>
              <div>
                <strong>消息记录加载失败</strong>
                <p>{{ messagesError }}</p>
              </div>
              <button type="button" class="btn btn-outline btn-sm" @click="reloadActiveMessages">
                <RefreshCw />
                重新加载
              </button>
            </div>

            <div v-else-if="messages.length === 0" class="chat-empty">
              <div class="empty-ai">
                <span class="empty-ai-ring empty-ai-ring--one" />
                <span class="empty-ai-ring empty-ai-ring--two" />
                <span class="empty-ai-core"><Sparkles /></span>
                <i class="empty-ai-dot empty-ai-dot--one" />
                <i class="empty-ai-dot empty-ai-dot--two" />
              </div>
              <span class="eyebrow">AURORA COPILOT</span>
              <h2>今天，想解决什么问题？</h2>
              <p>
                我可以检索知识库、查询工单进度，也能从历史案例里帮你找线索。
                把问题交给我，一起把它理清楚。
              </p>
              <div class="suggestion-grid">
                <button
                  v-for="suggestion in suggestions"
                  :key="suggestion.title"
                  type="button"
                  class="suggestion-card"
                  :class="`suggestion-card--${suggestion.tone}`"
                  :disabled="sending || streamingGlobal"
                  @click="useSuggestion(suggestion)"
                >
                  <span class="suggestion-icon"><component :is="suggestion.icon" /></span>
                  <span class="suggestion-copy">
                    <small>{{ suggestion.tag }}</small>
                    <strong>{{ suggestion.title }}</strong>
                  </span>
                  <ArrowUp class="suggestion-arrow" />
                </button>
              </div>
              <p class="empty-hint">
                <Sparkles />
                回答会结合知识库与历史工单，并展示引用来源
              </p>
            </div>

            <div v-else class="messages">
              <div
                v-for="message in messages"
                :key="message.id"
                class="message-row"
                :class="[`message-row--${message.role}`, { streaming: message.streaming }]"
              >
                <template v-if="message.role === 'user'">
                  <div class="user-message-content">
                    <div class="user-bubble">{{ message.content }}</div>
                    <span class="message-meta user-meta">
                      {{ auth.displayName }} · {{ message.createdAt ? formatRelative(message.createdAt) : '刚刚' }}
                    </span>
                  </div>
                  <span class="message-avatar message-avatar--user">{{ auth.initials }}</span>
                </template>

                <template v-else>
                  <span class="message-avatar message-avatar--assistant"><Sparkles /></span>
                  <div class="assistant-message-content">
                    <div class="assistant-name-row">
                      <span class="assistant-name">Aurora Copilot</span>
                      <span v-if="message.streaming" class="thinking-chip">
                        <i />
                        {{ message.tools.some((tool) => !tool.result) ? '正在调用工具' : '正在思考与生成' }}
                      </span>
                      <span v-else-if="message.status === 'partial'" class="pill pill-amber">
                        部分回答
                      </span>
                      <span v-else-if="message.status === 'failed'" class="pill pill-rose">
                        生成失败
                      </span>
                    </div>

                    <div v-if="message.tools.length" class="tool-stack">
                      <details
                        v-for="tool in message.tools"
                        :key="tool.id"
                        class="tool-card"
                        :class="{
                          failed: tool.result && tool.result.ok === false,
                          running: !tool.result,
                        }"
                        :open="Boolean(tool.result && tool.result.ok === false)"
                      >
                        <summary>
                          <span class="tool-state-icon">
                            <LoaderCircle v-if="!tool.result" class="spinning" />
                            <CheckCircle2 v-else-if="tool.result.ok !== false" />
                            <XCircle v-else />
                          </span>
                          <span class="tool-title">
                            <small><Wrench /> 工具调用</small>
                            <strong>{{ toolLabel(tool.name) }}</strong>
                          </span>
                          <span class="tool-status">{{ toolStatus(tool) }}</span>
                          <ChevronDown class="tool-chevron" />
                        </summary>
                        <div class="tool-detail">
                          <div class="tool-detail-row">
                            <span>工具标识</span>
                            <code>{{ tool.name }}</code>
                          </div>
                          <div v-if="hasToolArgs(tool)" class="tool-detail-block">
                            <span>调用参数</span>
                            <pre>{{ safeJsonPreview(tool.args) }}</pre>
                          </div>
                          <div
                            v-if="tool.result?.preview"
                            class="tool-detail-block"
                          >
                            <span>
                              结果预览
                              <em v-if="tool.result.truncated">已截断</em>
                            </span>
                            <pre>{{ tool.result.preview }}</pre>
                          </div>
                          <div v-if="tool.result?.message" class="tool-detail-message">
                            {{ tool.result.message }}
                          </div>
                        </div>
                      </details>
                    </div>

                    <div v-if="message.content" class="assistant-content">
                      <MarkdownContent :content="message.content" />
                      <span v-if="message.streaming" class="stream-cursor" aria-hidden="true" />
                    </div>
                    <div v-else-if="message.streaming" class="typing-indicator" aria-label="AI 正在生成回答">
                      <span />
                      <span />
                      <span />
                    </div>

                    <details v-if="message.sources.length" class="sources-panel" open>
                      <summary>
                        <span class="sources-summary-icon"><BookOpenText /></span>
                        <span>参考来源</span>
                        <em class="num">{{ message.sources.length }}</em>
                        <ChevronDown class="sources-chevron" />
                      </summary>
                      <div class="source-list">
                        <div
                          v-for="(source, index) in message.sources"
                          :key="`${source.chunk_id || source.ticket_no || index}`"
                          class="source-item"
                        >
                          <span class="source-icon" :class="{ history: source.type === 'history_ticket' }">
                            <component :is="sourceIcon(source)" />
                          </span>
                          <span class="source-copy">
                            <strong>{{ sourceTitle(source) }}</strong>
                            <small>{{ sourceSubtitle(source) }}</small>
                          </span>
                        </div>
                      </div>
                    </details>

                    <div v-if="message.warnings.length" class="message-warning">
                      <CircleAlert />
                      <div>
                        <p v-for="(warning, index) in message.warnings" :key="index">
                          {{ warningText(warning) }}
                        </p>
                      </div>
                    </div>

                    <div
                      v-if="assistantFailed(message)"
                      class="message-error"
                      :class="{ 'message-error--soft': message.status === 'partial' }"
                    >
                      <CircleAlert />
                      <div>
                        <strong>{{ assistantFailureTitle(message) }}</strong>
                        <p>{{ message.errorMessage }}</p>
                      </div>
                    </div>

                    <div v-if="!message.streaming" class="assistant-meta">
                      <span>{{ message.createdAt ? formatMonthDayTime(message.createdAt) : '刚刚' }}</span>
                      <template v-if="message.tokenCount">
                        <i />
                        <span class="num">{{ message.tokenCount }} tokens</span>
                      </template>
                      <template v-if="message.latencyMs">
                        <i />
                        <span>{{ formatDuration(message.latencyMs) }}</span>
                      </template>
                      <button
                        v-if="message.content"
                        type="button"
                        class="copy-btn"
                        aria-label="复制回答"
                        title="复制回答"
                        @click="copyAnswer(message)"
                      >
                        <Copy />
                        复制
                      </button>
                    </div>
                  </div>
                </template>
              </div>
            </div>
          </template>
        </div>

        <button
          v-if="!isNearBottom && messages.length > 0 && !loadingMessages"
          type="button"
          class="jump-bottom"
          aria-label="回到最新消息"
          @click="jumpToBottom"
        >
          <ArrowDown />
        </button>

        <footer class="composer-area">
          <div v-if="contextTicket" class="context-bar">
            <span class="context-icon"><TicketIcon /></span>
            <div class="context-copy">
              <small>正在围绕这张工单对话</small>
              <strong>{{ contextTicket.ticket_no }} · {{ contextTicket.title }}</strong>
            </div>
            <button
              v-if="pendingTicket"
              type="button"
              class="icon-btn"
              aria-label="取消关联工单"
              @click="clearPendingContext"
            >
              <X />
            </button>
          </div>

          <div class="composer-box" :class="{ disabled: !isOwnSession || loadingMessages }">
            <textarea
              ref="composerEl"
              v-model="composer"
              rows="1"
              maxlength="10000"
              :disabled="!isOwnSession || sending || loadingMessages"
              :placeholder="composerPlaceholder"
              aria-label="输入消息"
              @keydown="onComposerKeydown"
            />
            <div class="composer-bottom">
              <span class="composer-hint">
                <kbd>Enter</kbd> 发送
                <i />
                <kbd>Shift</kbd> + <kbd>Enter</kbd> 换行
              </span>
              <button
                v-if="streamingGlobal"
                type="button"
                class="send-btn send-btn--stop"
                @click="stopStreaming(true)"
              >
                <Square />
                停止生成
              </button>
              <button
                v-else
                type="button"
                class="send-btn"
                :disabled="!canSubmit"
                @click="sendMessage"
              >
                <ArrowUp />
                发送
              </button>
            </div>
          </div>
          <p class="composer-footnote">
            AI 生成内容仅供参考，请结合实际情况判断；重要操作前请人工确认。
          </p>
        </footer>
      </section>
    </div>
  </div>
</template>

<style scoped>
.assistant-page {
  height: calc(100dvh - var(--topbar-h) - 44px);
  min-height: 540px;
}

.chat-shell {
  position: relative;
  display: grid;
  height: 100%;
  min-height: 0;
  grid-template-columns: 286px minmax(0, 1fr);
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.9);
  border-radius: 26px;
  background: rgba(255, 255, 255, 0.65);
  box-shadow:
    0 28px 72px -42px rgba(20, 30, 80, 0.38),
    inset 0 1px 0 rgba(255, 255, 255, 0.9);
  backdrop-filter: blur(20px);
}

.sidebar-scrim {
  display: none;
}

.chat-sidebar {
  position: relative;
  z-index: 2;
  display: flex;
  min-width: 0;
  min-height: 0;
  flex-direction: column;
  border-right: 1px solid var(--line);
  background:
    radial-gradient(280px 200px at 0% 0%, rgba(111, 102, 246, 0.09), transparent 68%),
    linear-gradient(180deg, rgba(251, 252, 255, 0.88), rgba(246, 247, 253, 0.72));
}

.sidebar-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
  padding: 21px 18px 14px;
}

.sidebar-head h2 {
  margin-top: 8px;
  color: var(--ink);
  font-size: 19px;
  font-weight: 770;
  letter-spacing: -0.035em;
  line-height: 1.25;
}

.sidebar-new {
  display: inline-flex;
  width: 36px;
  height: 36px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border: 1px solid rgba(255, 255, 255, 0.2);
  border-radius: 11px;
  background: linear-gradient(135deg, #6864f3, #504cdf);
  box-shadow: 0 12px 22px -12px rgba(80, 78, 225, 0.65);
  color: #fff;
  transition:
    transform 0.2s var(--ease),
    box-shadow 0.2s ease;
}

.sidebar-new:hover {
  box-shadow: 0 16px 26px -12px rgba(80, 78, 225, 0.72);
  transform: translateY(-1px) rotate(4deg);
}

.sidebar-new svg {
  width: 17px;
  height: 17px;
}

.sidebar-search {
  display: flex;
  align-items: center;
  gap: 7px;
  margin: 0 14px 12px;
  padding: 0 6px 0 11px;
  border: 1px solid var(--line);
  border-radius: 11px;
  background: rgba(255, 255, 255, 0.72);
  transition:
    border-color 0.2s ease,
    box-shadow 0.2s ease;
}

.sidebar-search:focus-within {
  border-color: rgba(88, 86, 232, 0.42);
  box-shadow: 0 0 0 3px rgba(88, 86, 232, 0.075);
}

.sidebar-search > svg {
  width: 14px;
  height: 14px;
  flex: 0 0 auto;
  color: var(--muted-2);
}

.sidebar-search input {
  min-width: 0;
  height: 36px;
  flex: 1;
  border: 0;
  background: transparent;
  color: var(--ink);
  font-size: 11.5px;
  outline: none;
}

.sidebar-search input::placeholder {
  color: var(--muted-2);
}

.sidebar-search input::-webkit-search-cancel-button {
  display: none;
}

.sidebar-search .icon-btn {
  width: 25px;
  height: 25px;
  border-radius: 7px;
}

.sidebar-search .icon-btn svg {
  width: 12px;
  height: 12px;
}

.session-list-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 2px 20px 8px;
  color: var(--muted-2);
  font-size: 9.5px;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.session-list-head em {
  display: inline-flex;
  min-width: 20px;
  height: 18px;
  align-items: center;
  justify-content: center;
  padding: 0 5px;
  border-radius: 6px;
  background: rgba(18, 29, 71, 0.055);
  color: var(--muted);
  font-size: 8.5px;
  font-style: normal;
  font-weight: 750;
  letter-spacing: 0;
}

.session-list {
  display: flex;
  min-height: 0;
  flex: 1;
  flex-direction: column;
  gap: 3px;
  padding: 0 10px 12px;
  overflow-y: auto;
}

.session-item {
  position: relative;
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 9px 8px 9px 9px;
  border: 1px solid transparent;
  border-radius: 13px;
  cursor: pointer;
  transition:
    background 0.18s ease,
    border-color 0.18s ease;
}

.session-item:hover {
  background: rgba(255, 255, 255, 0.72);
}

.session-item:focus-visible {
  outline: 2px solid rgba(88, 86, 232, 0.45);
  outline-offset: -2px;
}

.session-item.active {
  border-color: rgba(88, 86, 232, 0.13);
  background:
    linear-gradient(100deg, rgba(238, 237, 255, 0.85), rgba(255, 255, 255, 0.72));
  box-shadow: 0 10px 22px -20px rgba(88, 86, 232, 0.55);
}

.session-icon {
  display: inline-flex;
  width: 31px;
  height: 31px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.8);
  color: var(--muted);
}

.session-item.active .session-icon {
  border-color: transparent;
  background: var(--primary);
  box-shadow: 0 8px 16px -9px rgba(88, 86, 232, 0.6);
  color: #fff;
}

.session-icon svg {
  width: 14px;
  height: 14px;
}

.session-copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 2px;
}

.session-copy strong {
  overflow: hidden;
  color: var(--ink-2);
  font-size: 11.5px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.session-item.active .session-copy strong {
  color: var(--ink);
  font-weight: 700;
}

.session-copy small {
  display: flex;
  align-items: center;
  gap: 5px;
  overflow: hidden;
  color: var(--muted-2);
  font-size: 9px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.other-member,
.linked-tag {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 2px;
  padding: 1px 5px;
  border-radius: 5px;
  font-size: 8px;
  font-weight: 700;
}

.other-member {
  background: var(--amber-soft);
  color: #a66a0a;
}

.linked-tag {
  background: var(--violet-soft);
  color: var(--violet);
}

.linked-tag svg {
  width: 9px;
  height: 9px;
}

.session-delete {
  display: inline-flex;
  width: 26px;
  height: 26px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 8px;
  background: transparent;
  color: #aeb5c6;
  opacity: 0;
  transition:
    opacity 0.18s ease,
    background 0.18s ease,
    color 0.18s ease;
}

.session-item:hover .session-delete,
.session-item:focus-within .session-delete,
.session-item.active .session-delete {
  opacity: 1;
}

.session-delete:hover:not(:disabled) {
  background: var(--rose-soft);
  color: var(--rose);
}

.session-delete svg {
  width: 14px;
  height: 14px;
}

.session-skeleton {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 10px 9px;
}

.session-skeleton-lines {
  min-width: 0;
  flex: 1;
}

.session-error {
  display: flex;
  align-items: center;
  flex-direction: column;
  padding: 25px 12px;
  text-align: center;
}

.session-error > svg {
  width: 22px;
  height: 22px;
  margin-bottom: 8px;
  color: var(--rose);
}

.session-error p {
  margin-bottom: 11px;
  color: var(--muted);
  font-size: 11px;
  line-height: 1.65;
}

.session-empty {
  display: flex;
  align-items: center;
  flex-direction: column;
  padding: 36px 16px 20px;
  text-align: center;
}

.session-empty-icon {
  display: inline-flex;
  width: 40px;
  height: 40px;
  align-items: center;
  justify-content: center;
  margin-bottom: 10px;
  border-radius: 13px;
  background: rgba(255, 255, 255, 0.8);
  box-shadow: var(--shadow-xs);
  color: var(--muted-2);
}

.session-empty-icon svg {
  width: 18px;
  height: 18px;
}

.session-empty strong {
  color: var(--ink-2);
  font-size: 12px;
  font-weight: 700;
}

.session-empty p {
  max-width: 190px;
  margin-top: 4px;
  color: var(--muted-2);
  font-size: 10px;
  line-height: 1.65;
}

.sidebar-foot {
  padding: 11px 16px 14px;
  border-top: 1px solid var(--line);
  color: var(--muted-2);
  font-size: 9px;
}

.sidebar-foot span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.sidebar-foot svg {
  width: 11px;
  height: 11px;
  color: var(--primary);
}

.chat-main {
  position: relative;
  display: flex;
  min-width: 0;
  min-height: 0;
  flex-direction: column;
  background:
    radial-gradient(560px 300px at 100% 0%, rgba(113, 102, 246, 0.07), transparent 68%),
    linear-gradient(180deg, rgba(252, 253, 255, 0.7), rgba(248, 249, 253, 0.62));
}

.chat-header {
  display: flex;
  min-height: 67px;
  align-items: center;
  gap: 12px;
  padding: 12px 22px;
  border-bottom: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.45);
  backdrop-filter: blur(12px);
}

.sidebar-toggle {
  display: none;
  flex: 0 0 auto;
}

.chat-heading {
  display: flex;
  min-width: 0;
  flex: 1;
  align-items: center;
  gap: 10px;
}

.chat-avatar {
  position: relative;
  display: inline-flex;
  width: 37px;
  height: 37px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 12px;
  background:
    radial-gradient(circle at 25% 18%, rgba(255, 255, 255, 0.42), transparent 40%),
    linear-gradient(140deg, #716cfa, #5551e4 50%, #2bbdae 118%);
  box-shadow: 0 10px 22px -12px rgba(80, 78, 225, 0.65);
  color: #fff;
}

.chat-avatar svg {
  width: 17px;
  height: 17px;
}

.chat-avatar i {
  position: absolute;
  right: -2px;
  bottom: -2px;
  width: 9px;
  height: 9px;
  border: 2px solid #f8f9fd;
  border-radius: 50%;
  background: #3cd5b6;
}

.chat-heading-copy {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 1px;
}

.chat-heading-copy h1 {
  overflow: hidden;
  color: var(--ink);
  font-size: 14px;
  font-weight: 750;
  letter-spacing: -0.015em;
  line-height: 1.4;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chat-heading-copy p {
  overflow: hidden;
  color: var(--muted-2);
  font-size: 9.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.chat-header-right {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 7px;
}

.header-ticket,
.sse-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 9px;
  border: 1px solid var(--line);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.66);
  color: var(--muted);
  font-size: 9.5px;
  font-weight: 650;
  white-space: nowrap;
}

.header-ticket svg {
  width: 12px;
  height: 12px;
  color: var(--primary);
}

.sse-chip {
  border-color: rgba(15, 180, 147, 0.12);
  background: rgba(226, 249, 243, 0.56);
  color: #078c72;
}

.sse-chip i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #12b595;
  box-shadow: 0 0 0 3px rgba(18, 181, 149, 0.12);
}

.readonly-banner {
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 8px 22px;
  border-bottom: 1px solid rgba(238, 155, 22, 0.15);
  background: rgba(255, 244, 221, 0.65);
  color: #99620a;
  font-size: 10.5px;
  font-weight: 600;
}

.readonly-banner svg {
  width: 13px;
  height: 13px;
  flex: 0 0 auto;
}

.chat-scroll {
  position: relative;
  min-height: 0;
  flex: 1;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 0 24px;
  scroll-behavior: smooth;
}

.messages {
  width: 100%;
  max-width: 860px;
  margin: 0 auto;
  padding: 26px 0 20px;
}

.message-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  animation: message-in 0.35s var(--ease) both;
}

.message-row + .message-row {
  margin-top: 25px;
}

@keyframes message-in {
  from {
    opacity: 0;
    transform: translateY(8px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.message-avatar {
  display: inline-flex;
  width: 32px;
  height: 32px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 11px;
  font-size: 10px;
  font-weight: 800;
}

.message-avatar--assistant {
  border: 1px solid rgba(88, 86, 232, 0.16);
  background:
    radial-gradient(circle at 25% 18%, rgba(255, 255, 255, 0.4), transparent 40%),
    linear-gradient(140deg, #7570fa, #5652e5 55%, #37b7b1);
  box-shadow: 0 9px 18px -11px rgba(80, 78, 225, 0.65);
  color: #fff;
}

.message-avatar--assistant svg {
  width: 15px;
  height: 15px;
}

.message-avatar--user {
  border: 1px solid rgba(255, 255, 255, 0.25);
  background:
    radial-gradient(circle at 25% 18%, rgba(255, 255, 255, 0.32), transparent 40%),
    linear-gradient(140deg, #3c466e, #252e52);
  color: #fff;
}

.message-row--user {
  justify-content: flex-end;
}

.user-message-content {
  display: flex;
  max-width: min(78%, 620px);
  align-items: flex-end;
  flex-direction: column;
  gap: 5px;
}

.user-bubble {
  padding: 11px 15px;
  border: 1px solid rgba(255, 255, 255, 0.16);
  border-radius: 17px 17px 5px 17px;
  background:
    linear-gradient(135deg, rgba(255, 255, 255, 0.13), transparent 42%),
    linear-gradient(135deg, #6662f2, #514ddd 72%, #4a46d2);
  box-shadow:
    0 16px 30px -20px rgba(80, 78, 225, 0.66),
    inset 0 1px 0 rgba(255, 255, 255, 0.16);
  color: #fff;
  font-size: 13px;
  line-height: 1.75;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.message-meta {
  color: var(--muted-2);
  font-size: 9px;
}

.user-meta {
  padding-right: 3px;
}

.assistant-message-content {
  min-width: 0;
  max-width: calc(100% - 42px);
  flex: 1;
}

.assistant-name-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
  min-height: 24px;
  margin-bottom: 3px;
}

.assistant-name {
  color: var(--ink-2);
  font-size: 11px;
  font-weight: 750;
  letter-spacing: 0.01em;
}

.thinking-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--primary);
  font-size: 9px;
  font-weight: 650;
}

.thinking-chip i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--primary);
  animation: thinking-blink 1.2s ease-in-out infinite;
}

@keyframes thinking-blink {
  50% {
    opacity: 0.35;
    transform: scale(0.8);
  }
}

.tool-stack {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin: 8px 0 10px;
}

.tool-card {
  overflow: hidden;
  border: 1px solid rgba(88, 86, 232, 0.11);
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.64);
  transition:
    border-color 0.2s ease,
    background 0.2s ease;
}

.tool-card.failed {
  border-color: rgba(233, 71, 101, 0.16);
  background: rgba(255, 246, 248, 0.7);
}

.tool-card summary {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 10px;
  cursor: pointer;
  list-style: none;
}

.tool-card summary::-webkit-details-marker {
  display: none;
}

.tool-state-icon {
  display: inline-flex;
  width: 25px;
  height: 25px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 8px;
  background: var(--primary-soft);
  color: var(--primary);
}

.tool-card.failed .tool-state-icon {
  background: var(--rose-soft);
  color: var(--rose);
}

.tool-state-icon svg {
  width: 13px;
  height: 13px;
}

.tool-title {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 0;
  line-height: 1.35;
}

.tool-title small {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  color: var(--muted-2);
  font-size: 8px;
  font-weight: 600;
}

.tool-title small svg {
  width: 9px;
  height: 9px;
}

.tool-title strong {
  overflow: hidden;
  color: var(--ink-2);
  font-size: 10.5px;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tool-status {
  flex: 0 0 auto;
  color: var(--muted-2);
  font-size: 9px;
  font-weight: 600;
  white-space: nowrap;
}

.tool-card.failed .tool-status {
  color: #c8324e;
}

.tool-chevron {
  width: 13px;
  height: 13px;
  flex: 0 0 auto;
  color: var(--muted-2);
  transition: transform 0.25s var(--ease);
}

.tool-card[open] .tool-chevron {
  transform: rotate(180deg);
}

.tool-detail {
  display: flex;
  flex-direction: column;
  gap: 7px;
  padding: 0 11px 11px 43px;
}

.tool-detail-row {
  display: flex;
  align-items: center;
  gap: 7px;
  color: var(--muted-2);
  font-size: 9px;
}

.tool-detail-row code {
  padding: 2px 5px;
  border-radius: 5px;
  background: rgba(88, 86, 232, 0.07);
  color: var(--primary-strong);
  font-family: var(--font-mono);
  font-size: 9px;
}

.tool-detail-block > span {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 4px;
  color: var(--muted-2);
  font-size: 9px;
  font-weight: 600;
}

.tool-detail-block em {
  padding: 1px 4px;
  border-radius: 4px;
  background: var(--amber-soft);
  color: #a66a0a;
  font-size: 8px;
  font-style: normal;
  font-weight: 700;
}

.tool-detail-block pre {
  max-height: 160px;
  margin: 0;
  padding: 8px 10px;
  overflow: auto;
  border: 1px solid var(--line);
  border-radius: 9px;
  background: rgba(247, 248, 253, 0.9);
  color: var(--ink-2);
  font-family: var(--font-mono);
  font-size: 9.5px;
  line-height: 1.65;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.tool-detail-message {
  color: #a83a50;
  font-size: 9.5px;
  line-height: 1.6;
}

.assistant-content {
  position: relative;
  display: inline-block;
  max-width: 100%;
  padding: 13px 16px;
  border: 1px solid rgba(255, 255, 255, 0.92);
  border-radius: 6px 17px 17px 17px;
  background:
    linear-gradient(150deg, rgba(255, 255, 255, 0.96), rgba(250, 251, 255, 0.85));
  box-shadow:
    0 14px 34px -28px rgba(20, 30, 80, 0.28),
    inset 0 1px 0 #fff;
}

.stream-cursor {
  display: inline-block;
  width: 2px;
  height: 14px;
  margin-left: 2px;
  border-radius: 2px;
  background: var(--primary);
  vertical-align: -2px;
  animation: blink-cursor 1s steps(1) infinite;
}

.typing-indicator {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 12px 15px;
  border: 1px solid rgba(255, 255, 255, 0.92);
  border-radius: 6px 16px 16px 16px;
  background: rgba(255, 255, 255, 0.85);
  box-shadow: var(--shadow-xs);
}

.typing-indicator span {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #8985ef;
  animation: typing-dot 1.2s ease-in-out infinite;
}

.typing-indicator span:nth-child(2) {
  animation-delay: 0.15s;
}

.typing-indicator span:nth-child(3) {
  animation-delay: 0.3s;
}

@keyframes typing-dot {
  0%,
  80%,
  100% {
    opacity: 0.3;
    transform: translateY(0);
  }
  40% {
    opacity: 1;
    transform: translateY(-4px);
  }
}

.sources-panel {
  margin-top: 9px;
  overflow: hidden;
  border: 1px solid rgba(44, 155, 230, 0.12);
  border-radius: 12px;
  background: rgba(244, 250, 255, 0.6);
}

.sources-panel summary {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 10px;
  cursor: pointer;
  list-style: none;
  color: var(--ink-2);
  font-size: 10px;
  font-weight: 700;
}

.sources-panel summary::-webkit-details-marker {
  display: none;
}

.sources-summary-icon {
  display: inline-flex;
  width: 22px;
  height: 22px;
  align-items: center;
  justify-content: center;
  border-radius: 7px;
  background: var(--sky-soft);
  color: #1c82c1;
}

.sources-summary-icon svg {
  width: 12px;
  height: 12px;
}

.sources-panel summary em {
  display: inline-flex;
  min-width: 17px;
  height: 17px;
  align-items: center;
  justify-content: center;
  padding: 0 4px;
  border-radius: 999px;
  background: rgba(44, 155, 230, 0.12);
  color: #1c82c1;
  font-size: 8.5px;
  font-style: normal;
  font-weight: 750;
}

.sources-chevron {
  width: 13px;
  height: 13px;
  margin-left: auto;
  color: var(--muted-2);
  transition: transform 0.25s var(--ease);
}

.sources-panel[open] .sources-chevron {
  transform: rotate(180deg);
}

.sources-panel .source-list {
  padding: 0 8px 8px;
}

.source-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 7px 8px;
  border-radius: 9px;
  background: rgba(255, 255, 255, 0.62);
}

.source-item + .source-item {
  margin-top: 4px;
}

.source-icon {
  display: inline-flex;
  width: 25px;
  height: 25px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 8px;
  background: var(--sky-soft);
  color: #1d84c3;
}

.source-icon.history {
  background: var(--violet-soft);
  color: var(--violet);
}

.source-icon svg {
  width: 12px;
  height: 12px;
}

.source-copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 1px;
}

.source-copy strong {
  overflow: hidden;
  color: var(--ink-2);
  font-size: 10.5px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.source-copy small {
  overflow: hidden;
  color: var(--muted-2);
  font-size: 9px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.message-warning,
.message-error {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  margin-top: 9px;
  padding: 9px 11px;
  border: 1px solid rgba(238, 155, 22, 0.16);
  border-radius: 11px;
  background: rgba(255, 244, 221, 0.68);
  color: #93600a;
  font-size: 10.5px;
  line-height: 1.65;
}

.message-error {
  border-color: rgba(233, 71, 101, 0.15);
  background: rgba(255, 233, 238, 0.66);
  color: #b92e4a;
}

.message-error--soft {
  border-color: rgba(238, 155, 22, 0.16);
  background: rgba(255, 244, 221, 0.62);
  color: #93600a;
}

.message-warning > svg,
.message-error > svg {
  width: 14px;
  height: 14px;
  flex: 0 0 auto;
  margin-top: 2px;
}

.message-warning p + p,
.message-error strong + p {
  margin-top: 2px;
}

.message-error strong {
  display: block;
  font-size: 10.5px;
  font-weight: 750;
}

.assistant-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 7px;
  padding-left: 2px;
  color: var(--muted-2);
  font-size: 9px;
}

.assistant-meta i {
  width: 2px;
  height: 2px;
  border-radius: 50%;
  background: #b9c0d2;
}

.copy-btn {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  margin-left: 4px;
  padding: 3px 6px;
  border-radius: 6px;
  background: transparent;
  color: var(--muted-2);
  font-size: 9px;
  font-weight: 600;
  transition:
    background 0.18s ease,
    color 0.18s ease;
}

.copy-btn:hover {
  background: var(--primary-soft);
  color: var(--primary);
}

.copy-btn svg {
  width: 11px;
  height: 11px;
}

.chat-empty {
  display: flex;
  width: 100%;
  max-width: 760px;
  min-height: 100%;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  margin: 0 auto;
  padding: 36px 8px 26px;
  text-align: center;
}

.empty-ai {
  position: relative;
  display: flex;
  width: 104px;
  height: 104px;
  align-items: center;
  justify-content: center;
  margin-bottom: 18px;
}

.empty-ai-core {
  position: relative;
  z-index: 2;
  display: inline-flex;
  width: 60px;
  height: 60px;
  align-items: center;
  justify-content: center;
  border: 1px solid rgba(255, 255, 255, 0.3);
  border-radius: 20px;
  background:
    radial-gradient(circle at 25% 18%, rgba(255, 255, 255, 0.44), transparent 40%),
    linear-gradient(140deg, #7671fb, #5652e5 50%, #2dbfb0 118%);
  box-shadow:
    0 22px 42px -16px rgba(76, 74, 224, 0.7),
    inset 0 1px 0 rgba(255, 255, 255, 0.36);
  color: #fff;
  animation: ai-core-float 5.5s ease-in-out infinite;
}

.empty-ai-core svg {
  width: 26px;
  height: 26px;
}

@keyframes ai-core-float {
  50% {
    transform: translateY(-6px) rotate(-4deg);
  }
}

.empty-ai-ring {
  position: absolute;
  border-radius: 50%;
  pointer-events: none;
}

.empty-ai-ring--one {
  inset: 0;
  border: 1px dashed rgba(88, 86, 232, 0.24);
  animation: slow-spin 24s linear infinite;
}

.empty-ai-ring--two {
  inset: 13px;
  border: 1px solid rgba(15, 180, 147, 0.18);
}

.empty-ai-dot {
  position: absolute;
  z-index: 3;
  width: 7px;
  height: 7px;
  border: 1.5px solid #f8f9fd;
  border-radius: 50%;
  background: #5ddcc4;
}

.empty-ai-dot--one {
  top: 12px;
  right: 15px;
}

.empty-ai-dot--two {
  bottom: 14px;
  left: 12px;
  background: #9b97f8;
}

.chat-empty .eyebrow {
  color: var(--primary);
}

.chat-empty h2 {
  margin-top: 10px;
  color: var(--ink);
  font-size: clamp(23px, 2.7vw, 31px);
  font-weight: 780;
  letter-spacing: -0.045em;
  line-height: 1.25;
}

.chat-empty > p {
  max-width: 480px;
  margin-top: 10px;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.8;
}

.suggestion-grid {
  display: grid;
  width: 100%;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  margin-top: 24px;
}

.suggestion-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 12px;
  border: 1px solid rgba(255, 255, 255, 0.93);
  border-radius: 16px;
  background:
    linear-gradient(145deg, rgba(255, 255, 255, 0.95), rgba(251, 252, 255, 0.8));
  box-shadow:
    0 12px 30px -26px rgba(20, 30, 80, 0.36),
    inset 0 1px 0 #fff;
  text-align: left;
  transition:
    transform 0.22s var(--ease),
    box-shadow 0.22s ease,
    border-color 0.22s ease;
}

.suggestion-card:hover:not(:disabled) {
  border-color: rgba(88, 86, 232, 0.22);
  box-shadow:
    0 20px 36px -25px rgba(20, 30, 80, 0.4),
    inset 0 1px 0 #fff;
  transform: translateY(-3px);
}

.suggestion-card:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}

.suggestion-icon {
  display: inline-flex;
  width: 36px;
  height: 36px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 11px;
}

.suggestion-icon svg {
  width: 17px;
  height: 17px;
}

.suggestion-card--violet .suggestion-icon {
  background: var(--violet-soft);
  color: var(--violet);
}

.suggestion-card--sky .suggestion-icon {
  background: var(--sky-soft);
  color: #208acc;
}

.suggestion-card--amber .suggestion-icon {
  background: var(--amber-soft);
  color: #c57e0e;
}

.suggestion-card--teal .suggestion-icon {
  background: var(--teal-soft);
  color: #078c72;
}

.suggestion-copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 2px;
}

.suggestion-copy small {
  color: var(--muted-2);
  font-size: 8.5px;
  font-weight: 650;
  letter-spacing: 0.02em;
}

.suggestion-copy strong {
  overflow: hidden;
  color: var(--ink-2);
  font-size: 11.5px;
  font-weight: 700;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.suggestion-arrow {
  width: 14px;
  height: 14px;
  flex: 0 0 auto;
  color: #b3b9ca;
  transform: rotate(45deg);
  transition:
    color 0.2s ease,
    transform 0.22s var(--ease);
}

.suggestion-card:hover:not(:disabled) .suggestion-arrow {
  color: var(--primary);
  transform: rotate(45deg) translateY(-2px);
}

.empty-hint {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  margin-top: 17px;
  color: var(--muted-2);
  font-size: 9.5px;
}

.empty-hint svg {
  width: 11px;
  height: 11px;
  color: var(--primary);
}

.messages-loading {
  max-width: 820px;
  margin: 0 auto;
  padding: 30px 0;
}

.message-loading-row {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  margin-bottom: 25px;
}

.message-loading-row.user {
  justify-content: flex-end;
}

.message-loading-row.user .skeleton:first-child {
  order: 2;
}

.message-loading-bubble {
  width: min(72%, 460px);
  padding: 14px 15px;
  border: 1px solid rgba(255, 255, 255, 0.9);
  border-radius: 4px 16px 16px 16px;
  background: rgba(255, 255, 255, 0.7);
}

.message-loading-row.user .message-loading-bubble {
  border-radius: 16px 16px 4px 16px;
  background: rgba(238, 237, 255, 0.6);
}

.messages-error {
  display: flex;
  max-width: 540px;
  align-items: center;
  gap: 11px;
  margin: 60px auto 20px;
  padding: 15px;
  border: 1px solid rgba(233, 71, 101, 0.15);
  border-radius: 16px;
  background: rgba(255, 245, 247, 0.72);
}

.messages-error-icon {
  display: inline-flex;
  width: 36px;
  height: 36px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 11px;
  background: var(--rose-soft);
  color: var(--rose);
}

.messages-error-icon svg {
  width: 17px;
  height: 17px;
}

.messages-error > div {
  min-width: 0;
  flex: 1;
}

.messages-error strong {
  display: block;
  color: var(--ink-2);
  font-size: 12px;
  font-weight: 700;
}

.messages-error p {
  margin-top: 2px;
  color: var(--muted);
  font-size: 10.5px;
  line-height: 1.6;
}

.messages-error .btn {
  flex: 0 0 auto;
}

.jump-bottom {
  position: absolute;
  z-index: 5;
  bottom: 150px;
  left: 50%;
  display: inline-flex;
  width: 34px;
  height: 34px;
  align-items: center;
  justify-content: center;
  border: 1px solid rgba(255, 255, 255, 0.9);
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.92);
  box-shadow: var(--shadow-md);
  color: var(--primary);
  transform: translateX(-50%);
  transition:
    transform 0.2s var(--ease),
    box-shadow 0.2s ease;
}

.jump-bottom:hover {
  box-shadow: 0 18px 32px -14px rgba(20, 30, 80, 0.35);
  transform: translateX(-50%) translateY(-2px);
}

.jump-bottom svg {
  width: 15px;
  height: 15px;
}

.composer-area {
  position: relative;
  z-index: 4;
  padding: 10px 24px 14px;
  border-top: 1px solid var(--line);
  background: rgba(250, 251, 255, 0.76);
  backdrop-filter: blur(18px);
}

.context-bar {
  display: flex;
  max-width: 860px;
  align-items: center;
  gap: 9px;
  margin: 0 auto 8px;
  padding: 8px 10px;
  border: 1px solid rgba(88, 86, 232, 0.13);
  border-radius: 12px;
  background: linear-gradient(100deg, rgba(238, 237, 255, 0.72), rgba(255, 255, 255, 0.7));
}

.context-icon {
  display: inline-flex;
  width: 27px;
  height: 27px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 8px;
  background: #fff;
  box-shadow: var(--shadow-xs);
  color: var(--primary);
}

.context-icon svg {
  width: 13px;
  height: 13px;
}

.context-copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 0;
  line-height: 1.4;
}

.context-copy small {
  color: var(--muted-2);
  font-size: 8px;
  font-weight: 600;
}

.context-copy strong {
  overflow: hidden;
  color: var(--ink-2);
  font-size: 10.5px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.context-bar .icon-btn {
  width: 26px;
  height: 26px;
  flex: 0 0 auto;
  border-radius: 8px;
}

.context-bar .icon-btn svg {
  width: 13px;
  height: 13px;
}

.composer-box {
  max-width: 860px;
  margin: 0 auto;
  padding: 10px 10px 8px 15px;
  border: 1px solid rgba(18, 29, 71, 0.13);
  border-radius: 17px;
  background: rgba(255, 255, 255, 0.92);
  box-shadow:
    0 16px 38px -26px rgba(20, 30, 80, 0.36),
    inset 0 1px 0 #fff;
  transition:
    border-color 0.2s ease,
    box-shadow 0.2s ease;
}

.composer-box:focus-within {
  border-color: rgba(88, 86, 232, 0.52);
  box-shadow:
    0 0 0 4px rgba(88, 86, 232, 0.075),
    0 18px 38px -26px rgba(20, 30, 80, 0.36);
}

.composer-box.disabled {
  background: rgba(247, 248, 252, 0.8);
}

.composer-box textarea {
  display: block;
  width: 100%;
  max-height: 150px;
  min-height: 24px;
  padding: 2px 4px 2px 0;
  overflow-y: auto;
  border: 0;
  background: transparent;
  color: var(--ink);
  font-family: var(--font-display);
  font-size: 13px;
  line-height: 1.7;
  outline: none;
  resize: none;
}

.composer-box textarea::placeholder {
  color: #9ca4b9;
}

.composer-box textarea:disabled {
  cursor: not-allowed;
}

.composer-bottom {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: 5px;
}

.composer-hint {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--muted-2);
  font-size: 8.5px;
  white-space: nowrap;
}

.composer-hint kbd {
  display: inline-flex;
  height: 18px;
  align-items: center;
  padding: 0 4px;
  border: 1px solid rgba(18, 29, 71, 0.1);
  border-bottom-width: 2px;
  border-radius: 5px;
  background: #fafbfe;
  color: var(--muted);
  font-family: var(--font-display);
  font-size: 8px;
  font-weight: 650;
}

.composer-hint i {
  width: 2px;
  height: 2px;
  border-radius: 50%;
  background: #b9c0d2;
}

.send-btn {
  display: inline-flex;
  height: 36px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  gap: 5px;
  padding: 0 14px;
  border: 1px solid rgba(255, 255, 255, 0.16);
  border-radius: 11px;
  background:
    linear-gradient(135deg, rgba(255, 255, 255, 0.16), transparent 42%),
    linear-gradient(135deg, #6662f2, #514ddd);
  box-shadow: 0 12px 22px -12px rgba(80, 78, 225, 0.65);
  color: #fff;
  font-size: 11px;
  font-weight: 700;
  transition:
    transform 0.2s var(--ease),
    box-shadow 0.2s ease,
    background 0.2s ease;
}

.send-btn:hover:not(:disabled) {
  box-shadow: 0 16px 26px -12px rgba(80, 78, 225, 0.72);
  transform: translateY(-1px);
}

.send-btn:disabled {
  cursor: not-allowed;
  opacity: 0.4;
  box-shadow: none;
}

.send-btn svg {
  width: 14px;
  height: 14px;
}

.send-btn--stop {
  border-color: rgba(233, 71, 101, 0.16);
  background: var(--rose-soft);
  box-shadow: none;
  color: #cb3450;
}

.send-btn--stop:hover:not(:disabled) {
  background: #ffdfe6;
  box-shadow: none;
}

.composer-footnote {
  max-width: 860px;
  margin: 6px auto 0;
  color: var(--muted-2);
  font-size: 8px;
  text-align: center;
}

.spinning {
  animation: slow-spin 0.9s linear infinite;
}

@media (max-width: 1100px) {
  .chat-shell {
    grid-template-columns: 250px minmax(0, 1fr);
  }

  .chat-header-right .header-ticket {
    display: none;
  }
}

@media (max-width: 980px) {
  .chat-shell {
    grid-template-columns: 1fr;
  }

  .chat-sidebar {
    position: absolute;
    top: 0;
    bottom: 0;
    left: 0;
    width: min(310px, 88vw);
    box-shadow: 20px 0 60px -26px rgba(5, 10, 35, 0.5);
    transform: translateX(-104%);
    transition: transform 0.36s var(--ease);
  }

  .chat-sidebar.open {
    transform: translateX(0);
  }

  .sidebar-scrim {
    position: absolute;
    z-index: 1;
    inset: 0;
    display: block;
    background: rgba(8, 13, 35, 0.42);
    backdrop-filter: blur(3px);
  }

  .sidebar-toggle {
    display: inline-flex;
  }
}

@media (max-width: 700px) {
  .assistant-page {
    height: calc(100dvh - var(--topbar-h) - 28px);
    min-height: 500px;
  }

  .chat-shell {
    border-radius: 20px;
  }

  .chat-header {
    min-height: 60px;
    padding: 10px 13px;
  }

  .chat-header-right .sse-chip {
    display: none;
  }

  .chat-heading-copy p {
    max-width: 210px;
  }

  .chat-scroll {
    padding: 0 12px;
  }

  .messages {
    padding: 18px 0 14px;
  }

  .message-row + .message-row {
    margin-top: 21px;
  }

  .message-avatar {
    width: 28px;
    height: 28px;
    border-radius: 9px;
    font-size: 9px;
  }

  .assistant-message-content {
    max-width: calc(100% - 36px);
  }

  .assistant-content {
    padding: 11px 12px;
  }

  .user-message-content {
    max-width: 82%;
  }

  .user-bubble {
    padding: 10px 12px;
    font-size: 12.5px;
  }

  .composer-area {
    padding: 9px 11px 10px;
  }

  .composer-hint {
    display: none;
  }

  .composer-bottom {
    justify-content: flex-end;
  }

  .composer-footnote {
    display: none;
  }

  .jump-bottom {
    bottom: 118px;
  }

  .chat-empty {
    padding-top: 18px;
  }

  .empty-ai {
    width: 82px;
    height: 82px;
    margin-bottom: 15px;
  }

  .empty-ai-core {
    width: 50px;
    height: 50px;
    border-radius: 16px;
  }

  .empty-ai-core svg {
    width: 22px;
    height: 22px;
  }

  .empty-ai-ring--two {
    inset: 10px;
  }

  .suggestion-grid {
    grid-template-columns: 1fr;
    gap: 8px;
    margin-top: 18px;
  }

  .suggestion-card {
    padding: 10px 11px;
  }

  .suggestion-copy strong {
    font-size: 11px;
  }
}

@media (max-width: 420px) {
  .chat-heading-copy p {
    display: none;
  }

  .chat-heading-copy h1 {
    font-size: 13px;
  }

  .send-btn {
    padding: 0 11px;
  }

  .tool-detail {
    padding-left: 11px;
  }
}
</style>

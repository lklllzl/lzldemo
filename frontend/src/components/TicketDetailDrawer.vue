<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  ArrowRight,
  BookOpenText,
  CalendarClock,
  CheckCircle2,
  CircleAlert,
  Clock3,
  FileText,
  History,
  Lightbulb,
  ListChecks,
  LoaderCircle,
  LockKeyhole,
  MessageSquareText,
  Pencil,
  RefreshCw,
  RotateCcw,
  Sparkles,
  Trash2,
  UserRound,
} from 'lucide-vue-next'

import { ticketsApi } from '@/api/tickets'
import AppDrawer from '@/components/AppDrawer.vue'
import AppModal from '@/components/AppModal.vue'
import CategoryChip from '@/components/CategoryChip.vue'
import PriorityBadge from '@/components/PriorityBadge.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import { useAuthStore } from '@/stores/auth'
import type {
  AnalysisResult,
  AnalysisSource,
  AnalysisTask,
  FaultType,
  TicketDetail,
  TicketPriority,
} from '@/types'
import { getErrorMessage } from '@/utils/error'
import { formatDateTime } from '@/utils/format'
import {
  ERROR_MESSAGE,
  FAULT_TYPES,
  TICKET_PRIORITIES,
  faultTypeMeta,
  priorityMeta,
  ticketStatusMeta,
} from '@/utils/labels'

const props = defineProps<{
  modelValue: boolean
  ticketId: number | null
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  changed: []
  edit: [ticket: TicketDetail]
  chat: [ticket: TicketDetail]
}>()

const auth = useAuthStore()

const ticket = ref<TicketDetail | null>(null)
const loading = ref(false)
const loadError = ref('')
const analysisTask = ref<AnalysisTask | null>(null)
const analysisBusy = ref(false)
const analysisError = ref('')
const actionBusy = ref('')

const solutionOpen = ref(false)
const solutionText = ref('')
const solutionError = ref('')
const solutionSubmitting = ref(false)

let pollTimer: number | null = null
let pollGeneration = 0
let pollStartedAt = 0
let pollFailures = 0

const canUpdate = computed(
  () => auth.hasPerm('ticket:update') && ticket.value?.status !== 'closed',
)
const canAnalyze = computed(() => auth.hasPerm('ticket:analyze'))
const canChat = computed(() => auth.hasPerm('chat:use'))
const canDelete = computed(() => auth.hasPerm('ticket:delete'))
const canTransition = computed(() => auth.hasPerm('ticket:transition'))

const isAnalyzing = computed(
  () =>
    analysisTask.value?.status === 'pending' || analysisTask.value?.status === 'running',
)
const analysisResult = computed<AnalysisResult | null>(() => {
  if (analysisTask.value?.status === 'done' && analysisTask.value.result) {
    return analysisTask.value.result
  }
  return ticket.value?.ai_analysis ?? null
})
const analysisFailed = computed(() => analysisTask.value?.status === 'failed')
const isShowingLatestResult = computed(
  () => analysisTask.value?.status === 'done' && Boolean(analysisTask.value.result),
)
const analysisStatusText = computed(() => {
  if (analysisTask.value?.status === 'pending') return '分析任务已进入队列，等待领取…'
  if (analysisTask.value?.status === 'running') return 'AI 正在检索知识并生成排查建议…'
  return ''
})
const resultCauses = computed(() => {
  const value = analysisResult.value?.possible_causes
  return Array.isArray(value) ? value.filter((item): item is string => Boolean(item)) : []
})
const resultSteps = computed(() => {
  const value = analysisResult.value?.steps
  return Array.isArray(value) ? value.filter((item): item is string => Boolean(item)) : []
})
const resultSources = computed<AnalysisSource[]>(() => {
  const value = analysisResult.value?.sources
  return Array.isArray(value) ? value : []
})
const resultWarnings = computed(() => {
  const value = analysisResult.value?.warnings
  if (!Array.isArray(value)) return []
  return value.map((item) => warningText(item)).filter(Boolean)
})
const suggestedFault = computed<FaultType | null>(() => {
  const value = analysisResult.value?.fault_type
  return value && FAULT_TYPES.includes(value as FaultType) ? (value as FaultType) : null
})
const suggestedPriority = computed<TicketPriority | null>(() => {
  const value = analysisResult.value?.priority_suggestion
  return value && TICKET_PRIORITIES.includes(value as TicketPriority)
    ? (value as TicketPriority)
    : null
})
const sortedLogs = computed(() => {
  const logs = [...(ticket.value?.status_logs ?? [])]
  logs.sort((a, b) => a.created_at.localeCompare(b.created_at) || a.id - b.id)
  return logs
})
const hasFooterActions = computed(
  () =>
    canChat.value ||
    canUpdate.value ||
    canDelete.value ||
    canTransition.value ||
    ticket.value?.status === 'closed',
)

function warningText(item: unknown): string {
  if (typeof item === 'string') return item
  if (item && typeof item === 'object') {
    const record = item as Record<string, unknown>
    if (typeof record.message === 'string' && record.message) return record.message
    if (typeof record.code === 'number') {
      return ERROR_MESSAGE[record.code] || `提示（错误码 ${record.code}）`
    }
  }
  return ''
}

function displayUser(id: number | null | undefined): string {
  if (!id) return '暂未分配'
  if (id === auth.user?.id) return `${auth.displayName}（我）`
  return `用户 #${id}`
}

function sourceIcon(source: AnalysisSource) {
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

function clearPolling(): void {
  pollGeneration += 1
  if (pollTimer !== null) {
    window.clearTimeout(pollTimer)
    pollTimer = null
  }
}

function schedulePoll(id: number, taskId: string): void {
  clearPolling()
  const generation = pollGeneration
  const tick = async (): Promise<void> => {
    if (generation !== pollGeneration) return
    if (!props.modelValue || props.ticketId !== id) return
    if (Date.now() - pollStartedAt > 180_000) {
      analysisBusy.value = false
      analysisError.value = '分析仍在进行中，请稍后重新打开工单查看结果'
      return
    }
    try {
      const task = await ticketsApi.getAnalysis(id, taskId)
      if (generation !== pollGeneration) return
      pollFailures = 0
      analysisTask.value = task
      if (task.status === 'done') {
        analysisBusy.value = false
        if (task.result && ticket.value) ticket.value.ai_analysis = task.result
        ElMessage.success('AI 分析已完成')
        emit('changed')
        return
      }
      if (task.status === 'failed') {
        analysisBusy.value = false
        ElMessage.error(task.error || 'AI 分析失败，请稍后重试')
        emit('changed')
        return
      }
      pollTimer = window.setTimeout(tick, 1500)
    } catch (error) {
      if (generation !== pollGeneration) return
      pollFailures += 1
      if (pollFailures >= 3) {
        analysisBusy.value = false
        analysisError.value = getErrorMessage(error, '获取分析状态失败，请稍后重试')
        return
      }
      pollTimer = window.setTimeout(tick, 2000)
    }
  }
  pollTimer = window.setTimeout(tick, 500)
}

async function loadAnalysisState(id: number): Promise<void> {
  try {
    const task = await ticketsApi.getAnalysis(id)
    if (props.ticketId !== id) return
    analysisTask.value = task
    if (task.status === 'pending' || task.status === 'running') {
      analysisBusy.value = true
      pollStartedAt = Date.now()
      pollFailures = 0
      if (task.task_id) schedulePoll(id, task.task_id)
    } else {
      analysisBusy.value = false
      if (task.status === 'done' && task.result && ticket.value) {
        ticket.value.ai_analysis = task.result
      }
    }
  } catch {
    // A ticket without a previous analysis returns 3001; this is the normal empty state.
  }
}

async function loadTicket(
  id: number,
  options: { silent?: boolean; keepTask?: boolean; refreshAnalysis?: boolean } = {},
): Promise<void> {
  if (!options.silent) {
    loading.value = true
    loadError.value = ''
    ticket.value = null
    if (!options.keepTask) {
      analysisTask.value = null
      analysisError.value = ''
    }
  }
  try {
    const detail = await ticketsApi.get(id)
    if (props.ticketId !== id) return
    ticket.value = detail
    if (!options.keepTask && options.refreshAnalysis !== false) {
      await loadAnalysisState(id)
    }
  } catch (error) {
    if (props.ticketId !== id) return
    if (!options.silent) loadError.value = getErrorMessage(error, '工单详情加载失败')
    else ElMessage.error(getErrorMessage(error, '刷新工单失败'))
  } finally {
    if (!options.silent) loading.value = false
  }
}

async function startAnalysis(): Promise<void> {
  if (!ticket.value || analysisBusy.value) return
  analysisError.value = ''
  analysisBusy.value = true
  analysisTask.value = { task_id: '', status: 'pending', ticket_id: ticket.value.id }
  pollStartedAt = Date.now()
  pollFailures = 0
  try {
    const started = await ticketsApi.analyze(ticket.value.id)
    analysisTask.value = {
      task_id: started.task_id,
      status: started.status,
      ticket_id: ticket.value.id,
    }
    ElMessage.info('AI 分析任务已提交，正在等待结果')
    schedulePoll(ticket.value.id, started.task_id)
  } catch (error) {
    analysisBusy.value = false
    analysisTask.value = null
    analysisError.value = getErrorMessage(error, '提交 AI 分析失败，请稍后重试')
    ElMessage.error(analysisError.value)
  }
}

async function changeStatus(
  target: 'processing' | 'closed',
  busyKey: 'process' | 'reopen' | 'close',
): Promise<void> {
  if (!ticket.value || actionBusy.value) return
  actionBusy.value = busyKey
  try {
    if (target === 'closed') {
      await ticketsApi.close(ticket.value.id)
    } else {
      await ticketsApi.changeStatus(ticket.value.id, target)
    }
    ElMessage.success(
      target === 'closed'
        ? '工单已关闭'
        : busyKey === 'reopen'
          ? '工单已重新打开'
          : '工单已开始处理',
    )
    await loadTicket(ticket.value.id, { silent: true, keepTask: true })
    emit('changed')
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '状态更新失败'))
  } finally {
    actionBusy.value = ''
  }
}

async function closeTicket(): Promise<void> {
  if (!ticket.value || actionBusy.value) return
  try {
    await ElMessageBox.confirm(
      '关闭后工单内容将不可再修改。确认问题已经解决并关闭这张工单吗？',
      '关闭工单',
      {
        confirmButtonText: '确认关闭',
        cancelButtonText: '再想想',
        type: 'warning',
      },
    )
  } catch {
    return
  }
  await changeStatus('closed', 'close')
}

function openSolutionModal(): void {
  solutionText.value = ''
  solutionError.value = ''
  solutionOpen.value = true
}

async function submitSolution(): Promise<void> {
  if (!ticket.value || solutionSubmitting.value) return
  const text = solutionText.value.trim()
  if (!text) {
    solutionError.value = '请填写处理方案，方便后续复盘与知识沉淀'
    return
  }
  solutionSubmitting.value = true
  solutionError.value = ''
  try {
    await ticketsApi.changeStatus(ticket.value.id, 'resolved', text)
    ElMessage.success('工单已标记为已解决')
    solutionOpen.value = false
    await loadTicket(ticket.value.id, { silent: true, keepTask: true })
    emit('changed')
  } catch (error) {
    solutionError.value = getErrorMessage(error, '提交处理方案失败')
  } finally {
    solutionSubmitting.value = false
  }
}

async function removeTicket(): Promise<void> {
  if (!ticket.value || actionBusy.value) return
  try {
    await ElMessageBox.confirm(
      `确认删除工单「${ticket.value.title}」吗？删除后该工单将不再出现在列表中。`,
      '删除工单',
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
  actionBusy.value = 'delete'
  try {
    await ticketsApi.remove(ticket.value.id)
    ElMessage.success('工单已删除')
    emit('changed')
    emit('update:modelValue', false)
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '删除工单失败'))
  } finally {
    actionBusy.value = ''
  }
}

function editTicket(): void {
  if (ticket.value) emit('edit', ticket.value)
}

function chatTicket(): void {
  if (ticket.value) emit('chat', ticket.value)
}

function reload(): void {
  if (props.ticketId && props.modelValue) {
    void loadTicket(props.ticketId, { silent: true, keepTask: true })
  }
}

defineExpose({ reload })

watch(
  () => [props.modelValue, props.ticketId] as const,
  ([open, id]) => {
    clearPolling()
    if (!open || !id) {
      analysisBusy.value = false
      return
    }
    void loadTicket(id)
  },
)

onBeforeUnmount(() => {
  clearPolling()
})
</script>

<template>
  <AppDrawer
    :model-value="modelValue"
    aria-label="工单详情"
    width="min(720px, 100vw)"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <!-- Loading -->
    <div v-if="loading" class="detail-state detail-skeleton">
      <div class="skeleton" style="width: 160px; height: 22px" />
      <div class="skeleton" style="width: 82%; height: 34px; margin-top: 20px" />
      <div class="skeleton" style="width: 58%; height: 16px; margin-top: 14px" />
      <div class="detail-skeleton-grid">
        <div v-for="n in 4" :key="n" class="skeleton" style="height: 70px" />
      </div>
      <div class="skeleton" style="height: 128px; margin-top: 20px" />
      <div class="skeleton" style="height: 200px; margin-top: 18px" />
    </div>

    <!-- Error -->
    <div v-else-if="loadError" class="detail-state detail-error">
      <div class="empty-orb"><CircleAlert /></div>
      <h3>工单详情加载失败</h3>
      <p>{{ loadError }}</p>
      <button
        v-if="ticketId"
        type="button"
        class="btn btn-primary"
        @click="loadTicket(ticketId)"
      >
        <RefreshCw />
        重新加载
      </button>
    </div>

    <!-- Detail -->
    <div v-else-if="ticket" class="drawer-content">
      <header class="detail-head">
        <div class="detail-topline">
          <span class="ticket-no">{{ ticket.ticket_no }}</span>
          <StatusBadge :status="ticket.status" />
          <PriorityBadge :priority="ticket.priority" />
        </div>
        <h2>{{ ticket.title }}</h2>
        <div class="detail-head-meta">
          <CategoryChip :category="ticket.fault_type" />
          <span class="meta-dot" />
          <span><Clock3 /> {{ formatDateTime(ticket.created_at) }} 创建</span>
        </div>
      </header>

      <div class="detail-body">
        <section class="meta-grid">
          <div class="meta-item">
            <span class="meta-icon"><UserRound /></span>
            <div>
              <small>创建人</small>
              <strong>{{ displayUser(ticket.creator_id) }}</strong>
            </div>
          </div>
          <div class="meta-item">
            <span class="meta-icon" style="--meta-color: #2c9be6; --meta-bg: #e7f4ff"><UserRound /></span>
            <div>
              <small>处理人</small>
              <strong :class="{ muted: !ticket.assignee_id }">{{ displayUser(ticket.assignee_id) }}</strong>
            </div>
          </div>
          <div class="meta-item">
            <span class="meta-icon" style="--meta-color: #0f9e84; --meta-bg: #e4f9f3"><CalendarClock /></span>
            <div>
              <small>最近更新</small>
              <strong>{{ formatDateTime(ticket.updated_at) }}</strong>
            </div>
          </div>
          <div class="meta-item">
            <span class="meta-icon" style="--meta-color: #bf790f; --meta-bg: #fff3dc"><CheckCircle2 /></span>
            <div>
              <small>解决时间</small>
              <strong :class="{ muted: !ticket.resolved_at }">{{ ticket.resolved_at ? formatDateTime(ticket.resolved_at) : '尚未解决' }}</strong>
            </div>
          </div>
        </section>

        <section class="detail-card">
          <div class="detail-card-head">
            <span class="detail-card-icon"><FileText /></span>
            <h3>故障描述</h3>
          </div>
          <p class="description-text">{{ ticket.description }}</p>
        </section>

        <section v-if="ticket.solution" class="detail-card solution-card">
          <div class="detail-card-head">
            <span class="detail-card-icon" style="background: var(--teal-soft); color: #078c72"><CheckCircle2 /></span>
            <h3>处理方案</h3>
            <span class="solution-tag">已沉淀</span>
          </div>
          <p class="description-text">{{ ticket.solution }}</p>
        </section>

        <!-- AI Analysis -->
        <section class="detail-card analysis-card">
          <div class="analysis-head">
            <div class="analysis-title">
              <span class="analysis-orb">
                <Sparkles />
                <i />
              </span>
              <div>
                <h3>AI 智能分析</h3>
                <small>基于知识库与历史工单生成</small>
              </div>
            </div>
            <button
              v-if="canAnalyze"
              type="button"
              class="btn btn-soft btn-sm"
              :disabled="analysisBusy"
              @click="startAnalysis"
            >
              <LoaderCircle v-if="analysisBusy" class="spin" />
              <RefreshCw v-else-if="analysisResult" />
              <Sparkles v-else />
              {{ analysisBusy ? '分析中…' : analysisResult ? '重新分析' : '开始分析' }}
            </button>
          </div>

          <div v-if="analysisError" class="analysis-error">
            <CircleAlert />
            <span>{{ analysisError }}</span>
          </div>

          <div v-if="analysisFailed" class="analysis-error">
            <CircleAlert />
            <div>
              <strong>本次 AI 分析未成功</strong>
              <p>{{ analysisTask?.error || ERROR_MESSAGE[analysisTask?.error_code || 0] || '请稍后重新发起分析' }}</p>
            </div>
          </div>

          <div v-if="isAnalyzing" class="analysis-progress">
            <div class="progress-head">
              <span class="progress-pulse" />
              <strong>{{ analysisStatusText }}</strong>
            </div>
            <div class="progress-track"><span /></div>
            <div class="progress-steps">
              <span><BookOpenText /> 检索知识库</span>
              <span><History /> 参考历史工单</span>
              <span><Lightbulb /> 生成排查建议</span>
            </div>
            <p>大模型分析通常需要 10–30 秒，结果会自动刷新。</p>
          </div>

          <template v-else-if="analysisResult">
            <div v-if="analysisResult.degraded" class="analysis-warning">
              <CircleAlert />
              本次分析在知识检索降级的情况下完成，建议人工复核。
            </div>
            <div v-if="resultWarnings.length" class="analysis-warning">
              <CircleAlert />
              <div>
                <p v-for="(warning, index) in resultWarnings" :key="index">{{ warning }}</p>
              </div>
            </div>

            <div v-if="suggestedFault || suggestedPriority || isShowingLatestResult" class="analysis-tags">
              <span v-if="isShowingLatestResult" class="pill pill-indigo">
                <Sparkles />
                最新分析
              </span>
              <span v-if="suggestedFault" class="suggestion-chip">
                <small>建议分类</small>
                <strong :style="{ color: faultTypeMeta[suggestedFault].color }">{{ suggestedFault }}</strong>
              </span>
              <span v-if="suggestedPriority" class="suggestion-chip">
                <small>建议优先级</small>
                <span class="priority" :class="priorityMeta[suggestedPriority].tone">
                  {{ suggestedPriority }} · {{ priorityMeta[suggestedPriority].label }}
                </span>
              </span>
              <span v-if="analysisTask?.updated_at" class="analysis-time">
                {{ formatDateTime(analysisTask.updated_at) }}
              </span>
            </div>

            <div v-if="analysisResult.analysis" class="analysis-section">
              <h4><Sparkles /> 综合分析</h4>
              <p class="analysis-summary">{{ analysisResult.analysis }}</p>
            </div>

            <div v-if="resultCauses.length" class="analysis-section">
              <h4><Lightbulb /> 可能原因</h4>
              <ul class="cause-list">
                <li v-for="(cause, index) in resultCauses" :key="index">
                  <span class="cause-index">{{ index + 1 }}</span>
                  <p>{{ cause }}</p>
                </li>
              </ul>
            </div>

            <div v-if="resultSteps.length" class="analysis-section">
              <h4><ListChecks /> 排查与处理步骤</h4>
              <ol class="step-list">
                <li v-for="(step, index) in resultSteps" :key="index">
                  <span class="step-index num">{{ String(index + 1).padStart(2, '0') }}</span>
                  <p>{{ step }}</p>
                </li>
              </ol>
            </div>

            <div v-if="resultSources.length" class="analysis-section sources-section">
              <h4><BookOpenText /> 参考来源 <small>{{ resultSources.length }}</small></h4>
              <div class="source-list">
                <div
                  v-for="(source, index) in resultSources"
                  :key="`${source.chunk_id || source.ticket_no || index}`"
                  class="source-item"
                >
                  <span class="source-icon" :class="{ history: source.type === 'history_ticket' }">
                    <component :is="sourceIcon(source)" />
                  </span>
                  <div class="source-copy">
                    <strong>{{ sourceTitle(source) }}</strong>
                    <small>{{ sourceSubtitle(source) }}</small>
                  </div>
                </div>
              </div>
            </div>

            <p class="analysis-disclaimer">
              <CircleAlert />
              AI 建议仅供参考，请结合现场情况判断并谨慎执行。
            </p>
          </template>

          <div v-else-if="!isAnalyzing && !analysisFailed && !analysisError" class="analysis-empty">
            <span class="analysis-empty-icon"><Sparkles /></span>
            <div>
              <strong>还没有分析记录</strong>
              <p v-if="canAnalyze">
                让 AI 先读一遍工单，检索知识库与历史案例，给出可能原因和下一步建议。
              </p>
              <p v-else>当前账号暂无发起 AI 分析的权限，请联系管理员。</p>
            </div>
            <button
              v-if="canAnalyze"
              type="button"
              class="btn btn-primary btn-sm"
              :disabled="analysisBusy"
              @click="startAnalysis"
            >
              <Sparkles />
              开始 AI 分析
            </button>
          </div>
        </section>

        <!-- Timeline -->
        <section class="detail-card timeline-card">
          <div class="detail-card-head">
            <span class="detail-card-icon" style="background: var(--violet-soft); color: var(--violet)"><History /></span>
            <h3>状态流转记录</h3>
            <small class="timeline-count">{{ sortedLogs.length }} 条</small>
          </div>
          <div v-if="sortedLogs.length" class="timeline">
            <div v-for="(log, index) in sortedLogs" :key="log.id" class="timeline-item">
              <div class="timeline-rail">
                <span
                  class="timeline-dot"
                  :style="{ '--dot-color': ticketStatusMeta[log.to_status].color }"
                >
                  <component :is="ticketStatusMeta[log.to_status].icon" />
                </span>
                <i v-if="index < sortedLogs.length - 1" />
              </div>
              <div class="timeline-content">
                <div class="timeline-change">
                  <span>{{ ticketStatusMeta[log.from_status].label }}</span>
                  <ArrowRight />
                  <strong :style="{ color: ticketStatusMeta[log.to_status].color }">
                    {{ ticketStatusMeta[log.to_status].label }}
                  </strong>
                </div>
                <div class="timeline-meta">
                  <span>操作人 {{ displayUser(log.operator_id) }}</span>
                  <i />
                  <span>{{ formatDateTime(log.created_at) }}</span>
                </div>
              </div>
            </div>
          </div>
          <div v-else class="timeline-empty">
            <Clock3 />
            <span>工单刚刚创建，还没有状态流转记录。</span>
          </div>
        </section>
      </div>

      <footer v-if="hasFooterActions" class="detail-actions">
        <div class="actions-left">
          <button
            v-if="canChat"
            type="button"
            class="btn btn-outline btn-sm"
            @click="chatTicket"
          >
            <MessageSquareText />
            咨询 AI 助手
          </button>
          <button
            v-if="canUpdate"
            type="button"
            class="btn btn-ghost btn-sm"
            @click="editTicket"
          >
            <Pencil />
            编辑
          </button>
          <button
            v-if="canDelete"
            type="button"
            class="btn btn-danger btn-sm"
            :disabled="Boolean(actionBusy)"
            @click="removeTicket"
          >
            <Trash2 />
            删除
          </button>
        </div>

        <div class="actions-right">
          <template v-if="ticket.status === 'pending'">
            <span v-if="!canTransition" class="waiting-chip">
              <Clock3 />
              等待受理
            </span>
            <button
              v-else
              type="button"
              class="btn btn-primary"
              :disabled="Boolean(actionBusy)"
              @click="changeStatus('processing', 'process')"
            >
              <LoaderCircle v-if="actionBusy === 'process'" class="spin" />
              <ArrowRight v-else />
              {{ actionBusy === 'process' ? '正在受理…' : '开始处理' }}
            </button>
          </template>
          <template v-else-if="ticket.status === 'processing'">
            <span v-if="!canTransition" class="waiting-chip waiting-chip--sky">
              <LoaderCircle />
              处理中
            </span>
            <button
              v-else
              type="button"
              class="btn btn-primary"
              @click="openSolutionModal"
            >
              <CheckCircle2 />
              标记为已解决
            </button>
          </template>
          <template v-else-if="ticket.status === 'resolved'">
            <template v-if="canTransition">
              <button
                type="button"
                class="btn btn-outline"
                :disabled="Boolean(actionBusy)"
                @click="changeStatus('processing', 'reopen')"
              >
                <LoaderCircle v-if="actionBusy === 'reopen'" class="spin" />
                <RotateCcw v-else />
                重新打开
              </button>
              <button
                type="button"
                class="btn btn-primary"
                :disabled="Boolean(actionBusy)"
                @click="closeTicket"
              >
                <LoaderCircle v-if="actionBusy === 'close'" class="spin" />
                <LockKeyhole v-else />
                {{ actionBusy === 'close' ? '正在关闭…' : '关闭工单' }}
              </button>
            </template>
            <span v-else class="waiting-chip waiting-chip--mint">
              <CheckCircle2 />
              已解决，等待确认
            </span>
          </template>
          <span v-else class="waiting-chip waiting-chip--slate">
            <LockKeyhole />
            已关闭，不可修改
          </span>
        </div>
      </footer>
    </div>
  </AppDrawer>

  <AppModal
    v-model="solutionOpen"
    title="标记为已解决"
    subtitle="写下处理方案，帮助后续相似故障更快被解决。"
    size="sm"
    :close-on-backdrop="!solutionSubmitting"
  >
    <div class="solution-modal">
      <label class="field">
        <span class="field-label"><span>处理方案 <em>*</em></span></span>
        <textarea
          v-model="solutionText"
          class="textarea"
          rows="6"
          maxlength="15000"
          placeholder="例如：重置 VPN 客户端配置并更新网关证书，重启客户端后连接恢复正常…"
        />
      </label>
      <p v-if="solutionError" class="field-error">{{ solutionError }}</p>
      <p class="field-hint">提交后工单会进入「已解决」，管理员可确认后关闭。</p>
    </div>
    <template #footer>
      <button type="button" class="btn btn-ghost" :disabled="solutionSubmitting" @click="solutionOpen = false">
        取消
      </button>
      <button type="button" class="btn btn-primary" :disabled="solutionSubmitting" @click="submitSolution">
        <LoaderCircle v-if="solutionSubmitting" class="spin" />
        <CheckCircle2 v-else />
        {{ solutionSubmitting ? '正在提交…' : '确认已解决' }}
      </button>
    </template>
  </AppModal>
</template>

<style scoped>
.drawer-content {
  display: flex;
  min-height: 100%;
  flex-direction: column;
}

.detail-state {
  display: flex;
  min-height: 70%;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  padding: 40px 28px;
  text-align: center;
}

.detail-skeleton {
  align-items: stretch;
  justify-content: flex-start;
  padding: 34px 30px;
  text-align: left;
}

.detail-skeleton-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 10px;
  margin-top: 22px;
}

.detail-error h3 {
  font-size: 17px;
  font-weight: 750;
}

.detail-error p {
  max-width: 320px;
  margin: 7px 0 18px;
  color: var(--muted);
  font-size: 12.5px;
}

.detail-head {
  padding: 30px 68px 20px 30px;
}

.detail-topline {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.ticket-no {
  margin-right: 2px;
  color: var(--muted);
  font-family: var(--font-mono);
  font-size: 10.5px;
  font-weight: 600;
  letter-spacing: 0.025em;
}

.detail-head h2 {
  margin-top: 13px;
  color: var(--ink);
  font-size: clamp(21px, 2.2vw, 26px);
  font-weight: 770;
  letter-spacing: -0.035em;
  line-height: 1.35;
}

.detail-head-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 9px;
  margin-top: 10px;
  color: var(--muted);
  font-size: 11px;
}

.detail-head-meta > span:last-child {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.detail-head-meta svg {
  width: 13px;
  height: 13px;
}

.meta-dot {
  width: 3px;
  height: 3px;
  border-radius: 50%;
  background: #b9c0d2;
}

.detail-body {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 15px;
  padding: 0 30px 26px;
}

.meta-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

.meta-item {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 10px;
  padding: 11px 12px;
  border: 1px solid rgba(255, 255, 255, 0.9);
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.68);
  box-shadow: var(--shadow-xs);
}

.meta-icon {
  display: inline-flex;
  width: 32px;
  height: 32px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 10px;
  background: var(--meta-bg, var(--primary-soft));
  color: var(--meta-color, var(--primary));
}

.meta-icon svg {
  width: 15px;
  height: 15px;
}

.meta-item > div {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 1px;
  line-height: 1.4;
}

.meta-item small {
  color: var(--muted-2);
  font-size: 9.5px;
  font-weight: 600;
}

.meta-item strong {
  overflow: hidden;
  color: var(--ink-2);
  font-size: 11.5px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.meta-item strong.muted {
  color: var(--muted-2);
  font-weight: 550;
}

.detail-card {
  border: 1px solid rgba(255, 255, 255, 0.9);
  border-radius: 20px;
  background: rgba(255, 255, 255, 0.78);
  box-shadow:
    0 14px 34px -30px rgba(20, 30, 80, 0.32),
    inset 0 1px 0 #fff;
  padding: 18px 20px;
}

.detail-card-head {
  display: flex;
  align-items: center;
  gap: 9px;
  margin-bottom: 12px;
}

.detail-card-icon {
  display: inline-flex;
  width: 29px;
  height: 29px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 9px;
  background: var(--primary-soft);
  color: var(--primary);
}

.detail-card-icon svg {
  width: 14px;
  height: 14px;
}

.detail-card-head h3 {
  color: var(--ink);
  font-size: 13px;
  font-weight: 750;
  letter-spacing: -0.01em;
}

.description-text {
  color: var(--ink-2);
  font-size: 13px;
  line-height: 1.85;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.solution-card {
  border-color: rgba(15, 180, 147, 0.16);
  background:
    linear-gradient(135deg, rgba(255, 255, 255, 0.9), rgba(235, 251, 247, 0.72));
}

.solution-tag {
  margin-left: auto;
  padding: 3px 8px;
  border-radius: 999px;
  background: var(--teal-soft);
  color: #078c72;
  font-size: 9.5px;
  font-weight: 700;
}

.analysis-card {
  position: relative;
  overflow: hidden;
  border-color: rgba(88, 86, 232, 0.13);
  background:
    radial-gradient(400px 200px at 100% 0%, rgba(120, 108, 246, 0.1), transparent 64%),
    radial-gradient(260px 200px at 0% 100%, rgba(27, 195, 175, 0.065), transparent 64%),
    rgba(255, 255, 255, 0.86);
  padding: 18px 20px 19px;
}

.analysis-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.analysis-title {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 10px;
}

.analysis-orb {
  position: relative;
  display: inline-flex;
  width: 34px;
  height: 34px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 11px;
  background:
    radial-gradient(circle at 25% 18%, rgba(255, 255, 255, 0.44), transparent 40%),
    linear-gradient(140deg, #7671fb, #5551e4 50%, #2bc3b2 115%);
  box-shadow: 0 10px 20px -10px rgba(80, 78, 225, 0.65);
  color: #fff;
}

.analysis-orb svg {
  width: 16px;
  height: 16px;
}

.analysis-orb i {
  position: absolute;
  top: -2px;
  right: -2px;
  width: 7px;
  height: 7px;
  border: 1.5px solid #fff;
  border-radius: 50%;
  background: #44d9bd;
}

.analysis-title h3 {
  color: var(--ink);
  font-size: 13.5px;
  font-weight: 760;
  letter-spacing: -0.015em;
  line-height: 1.35;
}

.analysis-title small {
  display: block;
  margin-top: 1px;
  color: var(--muted-2);
  font-size: 9.5px;
}

.analysis-progress {
  margin-top: 15px;
  padding: 14px 14px 13px;
  border: 1px solid rgba(88, 86, 232, 0.1);
  border-radius: 14px;
  background: rgba(245, 244, 255, 0.68);
}

.progress-head {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--ink-2);
  font-size: 11.5px;
}

.progress-head strong {
  font-weight: 650;
}

.progress-pulse {
  width: 7px;
  height: 7px;
  flex: 0 0 auto;
  border-radius: 50%;
  background: var(--primary);
  box-shadow: 0 0 0 4px rgba(88, 86, 232, 0.12);
  animation: progress-pulse 1.5s ease-in-out infinite;
}

@keyframes progress-pulse {
  50% {
    box-shadow: 0 0 0 8px rgba(88, 86, 232, 0.02);
    opacity: 0.7;
  }
}

.progress-track {
  position: relative;
  height: 5px;
  margin-top: 11px;
  overflow: hidden;
  border-radius: 999px;
  background: rgba(88, 86, 232, 0.1);
}

.progress-track span {
  position: absolute;
  top: 0;
  left: 0;
  width: 38%;
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, #7772ff, #48cdbd);
  animation: progress-slide 1.7s ease-in-out infinite;
}

@keyframes progress-slide {
  0% {
    transform: translateX(-110%);
  }
  100% {
    transform: translateX(310%);
  }
}

.progress-steps {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 15px;
  margin-top: 11px;
  color: var(--muted);
  font-size: 10px;
  font-weight: 600;
}

.progress-steps span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.progress-steps svg {
  width: 12px;
  height: 12px;
  color: var(--primary);
}

.analysis-progress > p {
  margin-top: 9px;
  color: var(--muted-2);
  font-size: 9.5px;
}

.analysis-error {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin-top: 13px;
  padding: 10px 12px;
  border: 1px solid rgba(233, 71, 101, 0.14);
  border-radius: 11px;
  background: rgba(255, 233, 238, 0.65);
  color: #bc2e4a;
  font-size: 11.5px;
  line-height: 1.6;
}

.analysis-error > svg {
  width: 15px;
  height: 15px;
  flex: 0 0 auto;
  margin-top: 2px;
}

.analysis-error strong {
  display: block;
  font-size: 11.5px;
  font-weight: 700;
}

.analysis-error p {
  margin-top: 2px;
  color: #a03a50;
  font-size: 11px;
}

.analysis-warning {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  margin-top: 13px;
  padding: 9px 11px;
  border: 1px solid rgba(238, 155, 22, 0.16);
  border-radius: 10px;
  background: rgba(255, 244, 221, 0.68);
  color: #956109;
  font-size: 11px;
  line-height: 1.6;
}

.analysis-warning > svg {
  width: 14px;
  height: 14px;
  flex: 0 0 auto;
  margin-top: 2px;
}

.analysis-tags {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 15px;
}

.suggestion-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 9px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: rgba(255, 255, 255, 0.78);
}

.suggestion-chip small {
  color: var(--muted-2);
  font-size: 9px;
  font-weight: 600;
}

.suggestion-chip strong {
  font-size: 11px;
  font-weight: 750;
}

.analysis-time {
  margin-left: auto;
  color: var(--muted-2);
  font-size: 9.5px;
}

.analysis-section {
  margin-top: 17px;
}

.analysis-section h4 {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--ink);
  font-size: 11.5px;
  font-weight: 750;
  letter-spacing: 0.005em;
}

.analysis-section h4 svg {
  width: 14px;
  height: 14px;
  color: var(--primary);
}

.analysis-section h4 small {
  display: inline-flex;
  min-width: 17px;
  height: 17px;
  align-items: center;
  justify-content: center;
  border-radius: 999px;
  background: var(--primary-soft);
  color: var(--primary-strong);
  font-size: 9px;
  font-weight: 750;
}

.analysis-summary {
  margin-top: 7px;
  color: var(--ink-2);
  font-size: 12.5px;
  line-height: 1.85;
  white-space: pre-wrap;
}

.cause-list {
  display: flex;
  flex-direction: column;
  gap: 7px;
  margin-top: 9px;
}

.cause-list li {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  padding: 9px 11px;
  border: 1px solid rgba(18, 29, 71, 0.055);
  border-radius: 11px;
  background: rgba(250, 251, 255, 0.7);
}

.cause-index {
  display: inline-flex;
  width: 19px;
  height: 19px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  margin-top: 2px;
  border-radius: 6px;
  background: var(--amber-soft);
  color: #ae6d08;
  font-size: 9.5px;
  font-weight: 800;
}

.cause-list p,
.step-list p {
  color: var(--ink-2);
  font-size: 12px;
  line-height: 1.75;
}

.step-list {
  display: flex;
  flex-direction: column;
  gap: 9px;
  margin-top: 10px;
}

.step-list li {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}

.step-index {
  display: inline-flex;
  width: 26px;
  height: 26px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border: 1px solid rgba(88, 86, 232, 0.12);
  border-radius: 9px;
  background: rgba(238, 237, 255, 0.66);
  color: var(--primary-strong);
  font-size: 9px;
  font-weight: 800;
  letter-spacing: 0.02em;
}

.step-list p {
  padding-top: 2px;
}

.sources-section {
  padding-top: 15px;
  border-top: 1px solid var(--line);
}

.source-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 9px;
}

.source-item {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 8px 9px;
  border: 1px solid rgba(18, 29, 71, 0.055);
  border-radius: 11px;
  background: rgba(255, 255, 255, 0.62);
}

.source-icon {
  display: inline-flex;
  width: 28px;
  height: 28px;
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
  width: 13px;
  height: 13px;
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
  font-size: 11.5px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.source-copy small {
  overflow: hidden;
  color: var(--muted-2);
  font-size: 9.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.analysis-disclaimer {
  display: flex;
  align-items: center;
  gap: 5px;
  margin-top: 15px;
  color: var(--muted-2);
  font-size: 9.5px;
}

.analysis-disclaimer svg {
  width: 12px;
  height: 12px;
  flex: 0 0 auto;
}

.analysis-empty {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 15px;
  padding: 14px;
  border: 1px dashed rgba(88, 86, 232, 0.17);
  border-radius: 14px;
  background: rgba(246, 245, 255, 0.5);
}

.analysis-empty-icon {
  display: inline-flex;
  width: 36px;
  height: 36px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 12px;
  background: #fff;
  box-shadow: var(--shadow-xs);
  color: var(--primary);
}

.analysis-empty-icon svg {
  width: 17px;
  height: 17px;
}

.analysis-empty > div {
  min-width: 0;
  flex: 1;
}

.analysis-empty strong {
  display: block;
  color: var(--ink-2);
  font-size: 11.5px;
  font-weight: 700;
}

.analysis-empty p {
  margin-top: 2px;
  color: var(--muted);
  font-size: 10.5px;
  line-height: 1.65;
}

.analysis-empty .btn {
  flex: 0 0 auto;
}

.timeline-count {
  margin-left: auto;
  color: var(--muted-2);
  font-size: 10px;
}

.timeline {
  padding: 2px 0 1px;
}

.timeline-item {
  display: flex;
  gap: 11px;
}

.timeline-rail {
  display: flex;
  width: 26px;
  flex: 0 0 auto;
  align-items: center;
  flex-direction: column;
}

.timeline-dot {
  display: inline-flex;
  width: 25px;
  height: 25px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 9px;
  background: color-mix(in srgb, var(--dot-color) 11%, white);
  color: var(--dot-color);
}

.timeline-dot svg {
  width: 12px;
  height: 12px;
}

.timeline-rail i {
  width: 1px;
  min-height: 22px;
  flex: 1;
  margin: 4px 0;
  background: rgba(18, 29, 71, 0.1);
}

.timeline-content {
  flex: 1;
  padding: 2px 0 16px;
}

.timeline-item:last-child .timeline-content {
  padding-bottom: 2px;
}

.timeline-change {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--muted);
  font-size: 11.5px;
  font-weight: 600;
}

.timeline-change svg {
  width: 12px;
  height: 12px;
  color: var(--muted-2);
}

.timeline-change strong {
  font-weight: 750;
}

.timeline-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
  margin-top: 4px;
  color: var(--muted-2);
  font-size: 9.5px;
}

.timeline-meta i {
  width: 2px;
  height: 2px;
  border-radius: 50%;
  background: #b8bfd1;
}

.timeline-empty {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 0 3px;
  color: var(--muted-2);
  font-size: 11px;
}

.timeline-empty svg {
  width: 15px;
  height: 15px;
}

.detail-actions {
  position: sticky;
  z-index: 2;
  bottom: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-top: auto;
  padding: 13px 22px 16px 30px;
  border-top: 1px solid rgba(18, 29, 71, 0.08);
  background: rgba(247, 248, 253, 0.9);
  backdrop-filter: blur(16px);
}

.actions-left,
.actions-right {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
}

.detail-actions .btn {
  min-height: 39px;
  padding: 0 14px;
  font-size: 12px;
}

.waiting-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 8px 11px;
  border-radius: 10px;
  background: var(--amber-soft);
  color: #a66808;
  font-size: 11px;
  font-weight: 700;
}

.waiting-chip--sky {
  background: var(--sky-soft);
  color: #1b7ebd;
}

.waiting-chip--mint {
  background: var(--teal-soft);
  color: #078c72;
}

.waiting-chip--slate {
  background: #eef1f7;
  color: #5e6982;
}

.waiting-chip svg {
  width: 13px;
  height: 13px;
}

.solution-modal {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.spin {
  animation: slow-spin 0.9s linear infinite;
}

@media (max-width: 640px) {
  .detail-head {
    padding: 22px 58px 15px 18px;
  }

  .detail-body {
    padding: 0 16px 20px;
  }

  .detail-card {
    padding: 15px;
    border-radius: 17px;
  }

  .meta-grid {
    grid-template-columns: 1fr;
  }

  .analysis-head {
    align-items: flex-start;
  }

  .analysis-empty {
    align-items: flex-start;
    flex-wrap: wrap;
  }

  .analysis-empty .btn {
    width: 100%;
  }

  .detail-actions {
    align-items: flex-start;
    flex-direction: column;
    padding: 12px 16px 15px;
  }

  .actions-right {
    width: 100%;
    justify-content: flex-end;
  }

  .detail-actions .btn {
    flex: 0 1 auto;
  }

  .detail-skeleton-grid {
    grid-template-columns: 1fr;
  }
}
</style>

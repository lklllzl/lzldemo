<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  ArrowRight,
  ArrowUpRight,
  BookOpenText,
  CheckCheck,
  ChevronRight,
  CircleAlert,
  Clock3,
  FilePlus2,
  FileText,
  LoaderCircle,
  RefreshCw,
  Sparkles,
  Ticket as TicketIcon,
  TrendingUp,
  WandSparkles,
} from 'lucide-vue-next'

import { chatApi } from '@/api/chat'
import { knowledgeApi } from '@/api/knowledge'
import { ticketsApi } from '@/api/tickets'
import CategoryChip from '@/components/CategoryChip.vue'
import EmptyState from '@/components/EmptyState.vue'
import PriorityBadge from '@/components/PriorityBadge.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import StatusDonut from '@/components/StatusDonut.vue'
import TrendBars from '@/components/TrendBars.vue'
import { useAuthStore } from '@/stores/auth'
import type {
  Conversation,
  KnowledgeDocument,
  Ticket,
  TicketStatus,
} from '@/types'
import {
  formatRelative,
  friendlyToday,
  greeting,
  parseServerDate,
} from '@/utils/format'
import {
  SOURCE_TYPE_LABEL,
  TICKET_STATUSES,
  ticketStatusMeta,
  vectorStatusMeta,
} from '@/utils/labels'

const router = useRouter()
const auth = useAuthStore()

const loading = ref(true)
const refreshing = ref(false)
const errorMessage = ref('')
const tickets = ref<Ticket[]>([])
const ticketTotal = ref(0)
const statusTotals = ref<Record<TicketStatus, number>>({
  pending: 0,
  processing: 0,
  resolved: 0,
  closed: 0,
})
const knowledge = ref<KnowledgeDocument[]>([])
const knowledgeTotal = ref(0)
const conversations = ref<Conversation[]>([])

const canCreateTicket = computed(() => auth.hasPerm('ticket:create'))
const canChat = computed(() => auth.hasPerm('chat:use'))
const canWriteKnowledge = computed(() => auth.hasPerm('knowledge:write'))

const greetingText = computed(() => `${greeting()}，${auth.displayName}`)

const weekly = computed(() => {
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  return Array.from({ length: 7 }, (_, index) => {
    const day = new Date(today)
    day.setDate(today.getDate() - (6 - index))
    const next = new Date(day)
    next.setDate(day.getDate() + 1)
    const value = tickets.value.filter((ticket) => {
      const created = parseServerDate(ticket.created_at)
      return created && created.getTime() >= day.getTime() && created.getTime() < next.getTime()
    }).length
    return {
      label: index === 6 ? '今天' : `${day.getMonth() + 1}/${day.getDate()}`,
      fullLabel: `${day.getMonth() + 1} 月 ${day.getDate()} 日`,
      value,
    }
  })
})

const weekTotal = computed(() => weekly.value.reduce((sum, item) => sum + item.value, 0))
const closedTotal = computed(() => statusTotals.value.resolved + statusTotals.value.closed)

const donutSegments = computed(() =>
  TICKET_STATUSES.map((status) => ({
    label: ticketStatusMeta[status].label,
    value: statusTotals.value[status],
    color: ticketStatusMeta[status].color || '#64748b',
  })),
)

const stats = computed(() => [
  {
    label: '工单总量',
    value: ticketTotal.value,
    icon: TicketIcon,
    tone: 'indigo',
    note: weekTotal.value > 0 ? `近 7 天新增 ${weekTotal.value} 个` : '工作台运行平稳',
    foot: '全部工单记录',
  },
  {
    label: '待处理',
    value: statusTotals.value.pending,
    icon: Clock3,
    tone: 'amber',
    note:
      ticketTotal.value > 0
        ? `${Math.round((statusTotals.value.pending / Math.max(ticketTotal.value, 1)) * 100)}% 的工单等待受理`
        : '暂无待受理工单',
    foot: '等待响应',
  },
  {
    label: '处理中',
    value: statusTotals.value.processing,
    icon: LoaderCircle,
    tone: 'sky',
    note: statusTotals.value.processing > 0 ? '团队正在定位与解决' : '当前没有进行中的工单',
    foot: '正在推进',
  },
  {
    label: '已闭环',
    value: closedTotal.value,
    icon: CheckCheck,
    tone: 'teal',
    note:
      ticketTotal.value > 0
        ? `闭环率 ${Math.round((closedTotal.value / Math.max(ticketTotal.value, 1)) * 100)}%`
        : '还没有已解决工单',
    foot: '已解决与已关闭',
  },
])

const recentTickets = computed(() => tickets.value.slice(0, 5))
const recentKnowledge = computed(() => knowledge.value.slice(0, 4))
const indexedCount = computed(
  () => knowledge.value.filter((item) => item.vector_status === 'indexed').length,
)
const failedCount = computed(
  () => knowledge.value.filter((item) => item.vector_status === 'failed').length,
)
const activeConversation = computed(() => conversations.value[0] ?? null)

function sourceIcon(type: KnowledgeDocument['source_type']) {
  return type === 'text' ? FileText : BookOpenText
}

async function loadData(silent = false): Promise<void> {
  if (silent) refreshing.value = true
  else loading.value = true
  errorMessage.value = ''
  const results = await Promise.allSettled([
    ticketsApi.list({ page: 1, page_size: 100 }),
    knowledgeApi.list({ page: 1, page_size: 100 }),
    chatApi.listSessions(1, 20),
    ...TICKET_STATUSES.map((status) => ticketsApi.list({ page: 1, page_size: 1, status })),
  ])

  const [ticketResult, knowledgeResult, chatResult, ...statusResults] = results
  let failures = 0

  if (ticketResult.status === 'fulfilled') {
    tickets.value = ticketResult.value.list
    ticketTotal.value = ticketResult.value.total
  } else {
    failures += 1
  }

  if (knowledgeResult.status === 'fulfilled') {
    knowledge.value = knowledgeResult.value.list
    knowledgeTotal.value = knowledgeResult.value.total
  } else {
    failures += 1
  }

  if (chatResult.status === 'fulfilled') {
    conversations.value = chatResult.value.list
  } else {
    failures += 1
  }

  const nextTotals: Record<TicketStatus, number> = {
    pending: 0,
    processing: 0,
    resolved: 0,
    closed: 0,
  }
  statusResults.forEach((result, index) => {
    const status = TICKET_STATUSES[index]
    if (status && result.status === 'fulfilled') {
      nextTotals[status] = result.value.total
    }
  })
  statusTotals.value = nextTotals

  if (failures === results.length) {
    errorMessage.value = '工作台数据加载失败，请确认后端服务已启动'
  } else if (failures > 0) {
    errorMessage.value = '部分数据暂时未能加载，已展示当前可用内容'
  }

  loading.value = false
  refreshing.value = false
}

function refresh(): void {
  if (loading.value || refreshing.value) return
  void loadData(true)
}

function openTicket(id: number): void {
  void router.push({ path: '/tickets', query: { ticket: String(id) } })
}

function openDocument(id: number): void {
  void router.push({ path: '/knowledge', query: { doc: String(id) } })
}

function goCreate(): void {
  if (!canCreateTicket.value) {
    ElMessage.info('当前账号没有创建工单的权限')
    return
  }
  void router.push({ path: '/tickets', query: { create: '1' } })
}

function goAssistant(): void {
  void router.push('/assistant')
}

onMounted(() => {
  void loadData()
})
</script>

<template>
  <div class="dashboard">
    <section class="hero-card">
      <div class="hero-pattern" aria-hidden="true" />
      <div class="hero-orb hero-orb--one" aria-hidden="true" />
      <div class="hero-orb hero-orb--two" aria-hidden="true" />
      <div class="hero-copy">
        <div class="hero-meta">
          <span class="hero-date">{{ friendlyToday() }}</span>
          <span class="hero-live"><i /> 工作台已同步</span>
        </div>
        <h1>{{ greetingText }}，<br /><span>今天也从容应对。</span></h1>
        <p>
          所有工单、知识与智能分析汇聚于此。从最需要关注的事情开始，
          <template v-if="canChat">或者直接让 AI 助手帮你一起排查。</template>
          <template v-else>一步步把问题处理妥当。</template>
        </p>
        <div class="hero-actions">
          <button type="button" class="hero-btn hero-btn--white" @click="goCreate">
            <FilePlus2 />
            新建工单
          </button>
          <button v-if="canChat" type="button" class="hero-btn hero-btn--ghost" @click="goAssistant">
            <Sparkles />
            问问 AI 助手
            <ArrowUpRight />
          </button>
        </div>
      </div>

      <div class="hero-focus">
        <div class="focus-header">
          <span>今日聚焦</span>
          <span class="focus-badge"><TrendingUp /> 实时</span>
        </div>
        <div class="focus-main">
          <div class="focus-ring">
            <svg viewBox="0 0 96 96">
              <circle cx="48" cy="48" r="38" fill="none" stroke="rgba(255,255,255,.12)" stroke-width="7" />
              <circle
                cx="48"
                cy="48"
                r="38"
                fill="none"
                stroke="url(#focus-gradient)"
                stroke-width="7"
                stroke-linecap="round"
                :stroke-dasharray="`${Math.max(14, closedTotal > 0 && ticketTotal > 0 ? (closedTotal / ticketTotal) * 239 : 0)} 239`"
                transform="rotate(-90 48 48)"
              />
              <defs>
                <linearGradient id="focus-gradient" x1="0" y1="0" x2="1" y2="1">
                  <stop offset="0%" stop-color="#9f9bff" />
                  <stop offset="100%" stop-color="#57e0c7" />
                </linearGradient>
              </defs>
            </svg>
            <div>
              <strong class="num">{{ closedTotal }}</strong>
              <small>已闭环</small>
            </div>
          </div>
          <div class="focus-numbers">
            <div>
              <span><i class="dot dot--amber" />待处理</span>
              <strong class="num">{{ statusTotals.pending }}</strong>
            </div>
            <div>
              <span><i class="dot dot--sky" />处理中</span>
              <strong class="num">{{ statusTotals.processing }}</strong>
            </div>
            <div>
              <span><i class="dot dot--mint" />知识文档</span>
              <strong class="num">{{ knowledgeTotal }}</strong>
            </div>
          </div>
        </div>
        <button v-if="activeConversation" type="button" class="focus-last" @click="goAssistant">
          <span class="focus-last-icon"><Sparkles /></span>
          <span class="focus-last-copy">
            <small>最近一次 AI 对话</small>
            <strong>{{ activeConversation.title || '未命名会话' }}</strong>
          </span>
          <ChevronRight />
        </button>
        <div v-else class="focus-last focus-last--empty">
          <span class="focus-last-icon"><WandSparkles /></span>
          <span class="focus-last-copy">
            <small>AI 助手随时待命</small>
            <strong>从一个运维问题开始</strong>
          </span>
        </div>
      </div>
    </section>

    <Transition name="fade-slide">
      <div v-if="errorMessage" class="data-alert">
        <CircleAlert />
        <span>{{ errorMessage }}</span>
        <button type="button" class="data-alert-btn" :disabled="loading || refreshing" @click="refresh">
          <RefreshCw :class="{ spinning: refreshing }" />
          重试
        </button>
      </div>
    </Transition>

    <template v-if="loading">
      <section class="stat-grid" aria-label="工作台指标加载中">
        <div v-for="index in 4" :key="index" class="stat-card stat-card--skeleton">
          <div class="skeleton" style="width: 42px; height: 42px; border-radius: 13px" />
          <div class="skeleton" style="width: 86px; height: 11px; margin-top: 20px" />
          <div class="skeleton" style="width: 112px; height: 32px; margin-top: 12px" />
          <div class="skeleton" style="width: 70%; height: 10px; margin-top: 14px" />
        </div>
      </section>
      <section class="dashboard-grid">
        <div class="card skeleton-card" style="height: 360px" />
        <div class="card skeleton-card" style="height: 360px" />
      </section>
    </template>

    <template v-else>
      <section class="stat-grid" aria-label="关键指标">
        <article v-for="(stat, index) in stats" :key="stat.label" class="stat-card" :class="`stat-card--${stat.tone}`" :style="{ '--delay': `${index * 60}ms` }">
          <div class="stat-top">
            <span class="stat-icon"><component :is="stat.icon" :class="{ 'icon-spin': stat.label === '处理中' && stat.value > 0 }" /></span>
            <span class="stat-foot">{{ stat.foot }}</span>
          </div>
          <p class="stat-label">{{ stat.label }}</p>
          <strong class="stat-value num">{{ stat.value }}</strong>
          <p class="stat-note">{{ stat.note }}</p>
          <span class="stat-glow" aria-hidden="true" />
        </article>
      </section>

      <section class="dashboard-grid">
        <div class="dashboard-main">
          <article class="card trend-card">
            <header class="section-head">
              <div class="section-head-title">
                <span class="section-icon"><TrendingUp /></span>
                <div>
                  <h2 class="section-title">工单脉搏</h2>
                  <small>最近 7 天新增工单 · 共 {{ weekTotal }} 个</small>
                </div>
              </div>
              <button type="button" class="btn btn-ghost btn-sm" :disabled="refreshing" @click="refresh">
                <RefreshCw :class="{ spinning: refreshing }" />
                刷新
              </button>
            </header>
            <div class="trend-body">
              <TrendBars :points="weekly" />
            </div>
            <div class="trend-foot">
              <div class="trend-insight">
                <span class="insight-icon"><Sparkles /></span>
                <p v-if="tickets.length">
                  最近一条工单由
                  <strong>#{{ tickets[0]?.creator_id }}</strong>
                  创建，当前状态为
                  <strong>{{ ticketStatusMeta[tickets[0]!.status].label }}</strong>。
                </p>
                <p v-else>还没有工单数据，创建第一张工单后这里会出现趋势变化。</p>
              </div>
              <button type="button" class="section-link" @click="router.push('/tickets')">
                全部工单
                <ArrowRight />
              </button>
            </div>
          </article>

          <article class="card recent-card">
            <header class="section-head">
              <div class="section-head-title">
                <span class="section-icon" style="background: var(--violet-soft); color: var(--violet)"><TicketIcon /></span>
                <div>
                  <h2 class="section-title">最近工单</h2>
                  <small>最新提交与状态更新</small>
                </div>
              </div>
              <button type="button" class="section-link" @click="router.push('/tickets')">
                查看全部
                <ArrowRight />
              </button>
            </header>

            <div v-if="recentTickets.length" class="recent-table-wrap">
              <table class="data-table recent-table">
                <thead>
                  <tr>
                    <th>工单</th>
                    <th>分类</th>
                    <th>优先级</th>
                    <th>状态</th>
                    <th>创建时间</th>
                    <th aria-label="操作" />
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="ticket in recentTickets" :key="ticket.id" @click="openTicket(ticket.id)">
                    <td>
                      <div class="cell-title">
                        <strong>{{ ticket.title }}</strong>
                        <span>{{ ticket.ticket_no }}</span>
                      </div>
                    </td>
                    <td><CategoryChip :category="ticket.fault_type" /></td>
                    <td><PriorityBadge :priority="ticket.priority" :show-label="false" /></td>
                    <td><StatusBadge :status="ticket.status" /></td>
                    <td class="time-cell">{{ formatRelative(ticket.created_at) }}</td>
                    <td><ChevronRight class="row-arrow" /></td>
                  </tr>
                </tbody>
              </table>
            </div>
            <EmptyState
              v-else
              :icon="TicketIcon"
              title="还没有工单"
              description="提交一张故障工单，开始记录每一次排查与解决过程。"
              :action-text="canCreateTicket ? '创建第一张工单' : undefined"
              @action="goCreate"
            />
          </article>
        </div>

        <div class="dashboard-side">
          <article class="card status-card">
            <header class="section-head">
              <div class="section-head-title">
                <span class="section-icon" style="background: var(--teal-soft); color: #07977f"><CheckCheck /></span>
                <div>
                  <h2 class="section-title">状态分布</h2>
                  <small>工单处理进度一览</small>
                </div>
              </div>
            </header>
            <div class="status-body">
              <StatusDonut :segments="donutSegments" />
              <ul class="status-legend">
                <li v-for="status in TICKET_STATUSES" :key="status">
                  <span class="legend-label">
                    <i :style="{ background: ticketStatusMeta[status].color }" />
                    {{ ticketStatusMeta[status].label }}
                  </span>
                  <strong class="num">{{ statusTotals[status] }}</strong>
                </li>
              </ul>
            </div>
          </article>

          <article class="card knowledge-card">
            <header class="section-head">
              <div class="section-head-title">
                <span class="section-icon" style="background: var(--amber-soft); color: #b9780d"><BookOpenText /></span>
                <div>
                  <h2 class="section-title">知识库</h2>
                  <small>{{ knowledgeTotal }} 篇文档 · {{ indexedCount }} 篇可检索</small>
                </div>
              </div>
              <button type="button" class="section-link" @click="router.push('/knowledge')">
                管理
                <ArrowRight />
              </button>
            </header>

            <div v-if="recentKnowledge.length" class="knowledge-list">
              <button
                v-for="doc in recentKnowledge"
                :key="doc.id"
                type="button"
                class="knowledge-item"
                @click="openDocument(doc.id)"
              >
                <span class="doc-icon">
                  <component :is="sourceIcon(doc.source_type)" />
                </span>
                <span class="doc-copy">
                  <strong>{{ doc.title }}</strong>
                  <small>{{ doc.category }} · {{ SOURCE_TYPE_LABEL[doc.source_type] }} · {{ formatRelative(doc.updated_at) }}</small>
                </span>
                <span class="doc-status" :class="`doc-status--${doc.vector_status}`" :title="vectorStatusMeta[doc.vector_status].label">
                  <LoaderCircle v-if="doc.vector_status === 'indexing' || doc.vector_status === 'reindexing'" />
                  <i v-else />
                </span>
              </button>
              <div v-if="failedCount > 0" class="knowledge-warning">
                <CircleAlert />
                {{ failedCount }} 篇文档索引失败，点击前往知识库处理
              </div>
            </div>
            <div v-else class="knowledge-empty">
              <span class="ke-icon"><BookOpenText /></span>
              <strong>知识库还是空的</strong>
              <p>录入运维手册或故障案例，AI 才有据可依。</p>
              <button
                type="button"
                class="btn btn-soft btn-sm"
                @click="router.push({ path: '/knowledge', query: canWriteKnowledge ? { create: '1' } : {} })"
              >
                {{ canWriteKnowledge ? '添加第一篇文档' : '查看知识库' }}
              </button>
            </div>
          </article>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.dashboard {
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.hero-card {
  position: relative;
  display: flex;
  min-height: 272px;
  align-items: stretch;
  justify-content: space-between;
  gap: 28px;
  overflow: hidden;
  padding: clamp(26px, 3vw, 38px) clamp(24px, 3.2vw, 44px);
  border: 1px solid rgba(255, 255, 255, 0.16);
  border-radius: 28px;
  background:
    radial-gradient(720px 400px at 86% 4%, rgba(116, 108, 255, 0.52), transparent 63%),
    radial-gradient(460px 320px at 56% 112%, rgba(39, 199, 181, 0.24), transparent 67%),
    linear-gradient(126deg, #121a42 0%, #1a1f56 45%, #24206b 100%);
  box-shadow:
    0 34px 70px -34px rgba(22, 27, 86, 0.6),
    inset 0 1px 0 rgba(255, 255, 255, 0.12);
  color: #fff;
}

.hero-pattern {
  position: absolute;
  inset: 0;
  opacity: 0.55;
  background-image:
    linear-gradient(rgba(255, 255, 255, 0.035) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.035) 1px, transparent 1px);
  background-size: 44px 44px;
  mask-image: linear-gradient(90deg, transparent 18%, #000 100%);
  pointer-events: none;
}

.hero-orb {
  position: absolute;
  border-radius: 50%;
  pointer-events: none;
}

.hero-orb--one {
  top: -180px;
  right: 17%;
  width: 430px;
  height: 430px;
  border: 1px solid rgba(255, 255, 255, 0.09);
  box-shadow:
    0 0 0 50px rgba(255, 255, 255, 0.024),
    0 0 0 106px rgba(255, 255, 255, 0.016);
}

.hero-orb--two {
  right: -70px;
  bottom: -130px;
  width: 280px;
  height: 280px;
  background: radial-gradient(circle at 35% 25%, rgba(146, 139, 255, 0.55), rgba(59, 56, 180, 0.08) 66%);
  filter: blur(4px);
}

.hero-copy {
  position: relative;
  z-index: 1;
  min-width: 0;
  flex: 1;
  max-width: 640px;
}

.hero-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  color: rgba(215, 222, 251, 0.68);
  font-size: 11px;
  font-weight: 600;
}

.hero-date {
  letter-spacing: 0.02em;
}

.hero-live {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 8px;
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.06);
  color: rgba(191, 244, 233, 0.86);
  font-size: 9px;
  letter-spacing: 0.02em;
}

.hero-live i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #62e0c1;
  box-shadow: 0 0 0 3px rgba(98, 224, 193, 0.15);
}

.hero-copy h1 {
  margin-top: 15px;
  color: #fff;
  font-size: clamp(28px, 3vw, 42px);
  font-weight: 760;
  letter-spacing: -0.045em;
  line-height: 1.22;
}

.hero-copy h1 span {
  background: linear-gradient(100deg, #d8d5ff 0%, #a2a0ff 40%, #70dfcf 100%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}

.hero-copy p {
  max-width: 560px;
  margin-top: 12px;
  color: rgba(211, 219, 250, 0.66);
  font-size: 12.5px;
  line-height: 1.8;
}

.hero-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 23px;
}

.hero-btn {
  display: inline-flex;
  height: 43px;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 0 17px;
  border: 1px solid transparent;
  border-radius: 12px;
  font-size: 12.5px;
  font-weight: 700;
  transition:
    transform 0.2s var(--ease),
    background 0.2s ease,
    box-shadow 0.2s ease;
}

.hero-btn:hover {
  transform: translateY(-1px);
}

.hero-btn svg {
  width: 16px;
  height: 16px;
}

.hero-btn--white {
  background: #fff;
  box-shadow: 0 16px 30px -14px rgba(0, 0, 0, 0.5);
  color: #202655;
}

.hero-btn--white:hover {
  box-shadow: 0 20px 36px -14px rgba(0, 0, 0, 0.55);
}

.hero-btn--ghost {
  border-color: rgba(255, 255, 255, 0.17);
  background: rgba(255, 255, 255, 0.075);
  color: #fff;
  backdrop-filter: blur(8px);
}

.hero-btn--ghost:hover {
  background: rgba(255, 255, 255, 0.13);
}

.hero-btn--ghost svg:last-child {
  width: 13px;
  height: 13px;
  opacity: 0.7;
}

.hero-focus {
  position: relative;
  z-index: 2;
  width: 252px;
  flex: 0 0 auto;
  align-self: center;
  padding: 17px 17px 14px;
  border: 1px solid rgba(255, 255, 255, 0.16);
  border-radius: 21px;
  background: rgba(255, 255, 255, 0.085);
  box-shadow:
    0 26px 48px -22px rgba(0, 0, 0, 0.55),
    inset 0 1px 0 rgba(255, 255, 255, 0.14);
  backdrop-filter: blur(20px);
}

.focus-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  color: rgba(255, 255, 255, 0.92);
  font-size: 11px;
  font-weight: 700;
}

.focus-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 2px 6px;
  border-radius: 999px;
  background: rgba(86, 224, 196, 0.14);
  color: #70e1ca;
  font-size: 8px;
  font-weight: 700;
}

.focus-badge svg {
  width: 10px;
  height: 10px;
}

.focus-main {
  display: flex;
  align-items: center;
  gap: 9px;
  margin-top: 12px;
}

.focus-ring {
  position: relative;
  width: 91px;
  height: 91px;
  flex: 0 0 auto;
}

.focus-ring svg {
  width: 100%;
  height: 100%;
}

.focus-ring > div {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  line-height: 1.2;
}

.focus-ring strong {
  color: #fff;
  font-size: 22px;
  font-weight: 760;
  letter-spacing: -0.04em;
}

.focus-ring small {
  color: rgba(205, 213, 245, 0.55);
  font-size: 8px;
}

.focus-numbers {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 7px;
}

.focus-numbers > div {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.focus-numbers span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: rgba(207, 215, 247, 0.62);
  font-size: 9.5px;
  white-space: nowrap;
}

.focus-numbers strong {
  color: #fff;
  font-size: 12px;
  font-weight: 700;
}

.dot {
  width: 5px;
  height: 5px;
  border-radius: 50%;
}

.dot--amber {
  background: #ffc25a;
}

.dot--sky {
  background: #70c4ff;
}

.dot--mint {
  background: #66e0ca;
}

.focus-last {
  display: flex;
  width: 100%;
  align-items: center;
  gap: 8px;
  margin-top: 12px;
  padding: 9px 9px 0 0;
  border-top: 1px solid rgba(255, 255, 255, 0.1);
  background: transparent;
  text-align: left;
}

.focus-last-icon {
  display: inline-flex;
  width: 28px;
  height: 28px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 9px;
  background: rgba(255, 255, 255, 0.1);
  color: #b9b5ff;
}

.focus-last-icon svg {
  width: 14px;
  height: 14px;
}

.focus-last-copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 1px;
}

.focus-last-copy small {
  color: rgba(199, 208, 242, 0.46);
  font-size: 8px;
}

.focus-last-copy strong {
  overflow: hidden;
  color: rgba(255, 255, 255, 0.9);
  font-size: 10px;
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.focus-last > svg {
  width: 13px;
  height: 13px;
  color: rgba(255, 255, 255, 0.36);
}

.focus-last:not(.focus-last--empty):hover .focus-last-copy strong {
  color: #fff;
  text-decoration: underline;
  text-underline-offset: 3px;
}

.data-alert {
  display: flex;
  align-items: center;
  gap: 9px;
  margin-top: -8px;
  padding: 10px 14px;
  border: 1px solid rgba(238, 155, 22, 0.18);
  border-radius: 13px;
  background: rgba(255, 244, 221, 0.7);
  color: #9c650c;
  font-size: 12px;
  font-weight: 600;
}

.data-alert > svg {
  width: 16px;
  height: 16px;
  flex: 0 0 auto;
}

.data-alert-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  margin-left: auto;
  padding: 5px 9px;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.7);
  color: #9c650c;
  font-size: 11px;
  font-weight: 700;
}

.data-alert-btn svg {
  width: 12px;
  height: 12px;
}

.stat-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
}

.stat-card {
  position: relative;
  overflow: hidden;
  min-height: 178px;
  padding: 20px 21px 18px;
  border: 1px solid rgba(255, 255, 255, 0.9);
  border-radius: 22px;
  background:
    linear-gradient(145deg, rgba(255, 255, 255, 0.96), rgba(255, 255, 255, 0.77));
  box-shadow:
    0 16px 44px -30px rgba(20, 30, 80, 0.32),
    inset 0 1px 0 #fff;
  animation: card-enter 0.55s var(--ease) both;
  animation-delay: var(--delay, 0ms);
  transition:
    transform 0.25s var(--ease),
    box-shadow 0.25s ease;
}

.stat-card:not(.stat-card--skeleton):hover {
  box-shadow:
    0 24px 48px -28px rgba(20, 30, 80, 0.36),
    inset 0 1px 0 #fff;
  transform: translateY(-3px);
}

.stat-card--skeleton {
  animation: none;
}

@keyframes card-enter {
  from {
    opacity: 0;
    transform: translateY(12px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.stat-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.stat-icon {
  display: inline-flex;
  width: 42px;
  height: 42px;
  align-items: center;
  justify-content: center;
  border-radius: 13px;
  background: var(--stat-soft, var(--primary-soft));
  color: var(--stat-color, var(--primary));
}

.stat-icon svg {
  width: 20px;
  height: 20px;
}

.stat-icon .icon-spin {
  animation: slow-spin 4s linear infinite;
}

.stat-card--indigo {
  --stat-color: #5d59e8;
  --stat-soft: #eeedff;
}

.stat-card--amber {
  --stat-color: #cf850c;
  --stat-soft: #fff3dc;
}

.stat-card--sky {
  --stat-color: #218bcb;
  --stat-soft: #e5f3ff;
}

.stat-card--teal {
  --stat-color: #088f77;
  --stat-soft: #e1f9f2;
}

.stat-foot {
  color: var(--muted-2);
  font-size: 9.5px;
  font-weight: 650;
  letter-spacing: 0.03em;
}

.stat-label {
  margin-top: 15px;
  color: var(--muted);
  font-size: 12px;
  font-weight: 650;
}

.stat-value {
  display: block;
  margin-top: 3px;
  color: var(--ink);
  font-size: 34px;
  font-weight: 780;
  letter-spacing: -0.055em;
  line-height: 1.15;
}

.stat-note {
  margin-top: 6px;
  overflow: hidden;
  color: var(--muted-2);
  font-size: 10.5px;
  line-height: 1.55;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.stat-glow {
  position: absolute;
  top: -40px;
  right: -38px;
  width: 118px;
  height: 118px;
  border-radius: 50%;
  background: var(--stat-soft);
  filter: blur(28px);
  opacity: 0.7;
  pointer-events: none;
}

.dashboard-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.45fr) minmax(310px, 0.78fr);
  align-items: start;
  gap: 20px;
}

.dashboard-main,
.dashboard-side {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 20px;
}

.skeleton-card {
  overflow: hidden;
}

.trend-body {
  padding: 4px 24px 0;
}

.trend-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin: 4px 24px 0;
  padding: 15px 0 20px;
  border-top: 1px solid var(--line);
}

.trend-insight {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 9px;
}

.insight-icon {
  display: inline-flex;
  width: 28px;
  height: 28px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 9px;
  background: linear-gradient(140deg, var(--primary-soft), var(--teal-soft));
  color: var(--primary);
}

.insight-icon svg {
  width: 13px;
  height: 13px;
}

.trend-insight p {
  color: var(--muted);
  font-size: 11px;
  line-height: 1.6;
}

.trend-insight strong {
  color: var(--ink-2);
  font-weight: 700;
}

.recent-table-wrap {
  padding: 8px 12px 8px;
  overflow-x: auto;
}

.recent-table {
  min-width: 660px;
}

.recent-table th {
  padding-top: 13px;
  padding-bottom: 10px;
}

.recent-table td {
  padding-top: 12px;
  padding-bottom: 12px;
}

.recent-table .cell-title {
  max-width: 250px;
}

.time-cell {
  color: var(--muted-2);
  font-size: 11px;
  white-space: nowrap;
}

.row-arrow {
  width: 15px;
  height: 15px;
  color: #b2b8ca;
  transition:
    transform 0.2s var(--ease),
    color 0.2s ease;
}

.recent-table tbody tr:hover .row-arrow {
  color: var(--primary);
  transform: translateX(3px);
}

.status-body {
  display: flex;
  align-items: center;
  gap: 20px;
  padding: 20px 24px 25px;
}

.status-legend {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 11px;
}

.status-legend li {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.legend-label {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  color: var(--muted);
  font-size: 11.5px;
  font-weight: 600;
}

.legend-label i {
  width: 7px;
  height: 7px;
  border-radius: 50%;
}

.status-legend strong {
  color: var(--ink);
  font-size: 13px;
  font-weight: 750;
}

.knowledge-list {
  padding: 10px 14px 18px;
}

.knowledge-item {
  display: flex;
  width: 100%;
  align-items: center;
  gap: 10px;
  padding: 10px 9px;
  border-radius: 13px;
  background: transparent;
  text-align: left;
  transition:
    background 0.18s ease,
    transform 0.2s var(--ease);
}

.knowledge-item:hover {
  background: rgba(88, 86, 232, 0.045);
  transform: translateX(2px);
}

.doc-icon {
  display: inline-flex;
  width: 35px;
  height: 35px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--line);
  border-radius: 11px;
  background: #fbfcff;
  color: var(--primary);
}

.doc-icon svg {
  width: 16px;
  height: 16px;
}

.doc-copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 2px;
}

.doc-copy strong {
  overflow: hidden;
  color: var(--ink-2);
  font-size: 12px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.doc-copy small {
  overflow: hidden;
  color: var(--muted-2);
  font-size: 9.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.doc-status {
  display: inline-flex;
  width: 16px;
  height: 16px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
}

.doc-status i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #6d7891;
  box-shadow: 0 0 0 3px rgba(109, 120, 145, 0.1);
}

.doc-status--indexed i {
  background: #12b596;
  box-shadow: 0 0 0 3px rgba(18, 181, 150, 0.12);
}

.doc-status--failed i {
  background: #eb4c68;
  box-shadow: 0 0 0 3px rgba(235, 76, 104, 0.12);
}

.doc-status svg {
  width: 13px;
  height: 13px;
  color: var(--sky);
  animation: slow-spin 2.8s linear infinite;
}

.knowledge-warning {
  display: flex;
  align-items: center;
  gap: 6px;
  margin: 6px 9px 0;
  padding: 8px 10px;
  border-radius: 10px;
  background: var(--rose-soft);
  color: #c33752;
  font-size: 10.5px;
  font-weight: 600;
}

.knowledge-warning svg {
  width: 13px;
  height: 13px;
  flex: 0 0 auto;
}

.knowledge-empty {
  display: flex;
  align-items: center;
  flex-direction: column;
  padding: 25px 22px 28px;
  text-align: center;
}

.ke-icon {
  display: inline-flex;
  width: 48px;
  height: 48px;
  align-items: center;
  justify-content: center;
  margin-bottom: 11px;
  border-radius: 16px;
  background: linear-gradient(145deg, var(--amber-soft), #fff8eb);
  color: #c27d0e;
}

.ke-icon svg {
  width: 22px;
  height: 22px;
}

.knowledge-empty strong {
  font-size: 13px;
  font-weight: 700;
}

.knowledge-empty p {
  max-width: 240px;
  margin: 5px 0 14px;
  color: var(--muted);
  font-size: 11px;
  line-height: 1.65;
}

.spinning {
  animation: slow-spin 0.9s linear infinite;
}

@media (max-width: 1280px) {
  .stat-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .dashboard-grid {
    grid-template-columns: minmax(0, 1.25fr) minmax(290px, 0.8fr);
  }
}

@media (max-width: 1080px) {
  .dashboard-grid {
    grid-template-columns: 1fr;
  }

  .dashboard-side {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    align-items: start;
  }
}

@media (max-width: 960px) {
  .hero-card {
    align-items: flex-start;
    flex-direction: column;
  }

  .hero-focus {
    width: 100%;
    max-width: 420px;
    align-self: flex-start;
  }

  .focus-main {
    gap: 16px;
  }

  .focus-numbers {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 16px;
  }

  .focus-numbers > div {
    flex-direction: column;
    align-items: flex-start;
    gap: 3px;
  }
}

@media (max-width: 760px) {
  .stat-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
  }

  .stat-card {
    min-height: 158px;
    padding: 17px;
  }

  .stat-value {
    font-size: 29px;
  }

  .dashboard-side {
    display: flex;
  }

  .trend-body {
    padding: 4px 14px 0;
  }

  .trend-foot {
    align-items: flex-start;
    flex-direction: column;
    margin: 4px 18px 0;
  }

  .status-body {
    padding: 18px 20px 23px;
  }
}

@media (max-width: 480px) {
  .hero-card {
    padding: 23px 19px;
    border-radius: 24px;
  }

  .hero-copy h1 {
    font-size: 28px;
  }

  .hero-btn {
    flex: 1;
    min-width: 130px;
  }

  .focus-numbers {
    grid-template-columns: 1fr;
  }

  .focus-numbers > div {
    flex-direction: row;
    align-items: center;
  }

  .stat-note {
    white-space: normal;
  }
}
</style>

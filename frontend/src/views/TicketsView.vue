<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  ChevronRight,
  CircleAlert,
  Plus,
  RefreshCw,
  RotateCcw,
  Search,
  Ticket as TicketIcon,
  X,
} from 'lucide-vue-next'

import { ticketsApi } from '@/api/tickets'
import EmptyState from '@/components/EmptyState.vue'
import PageHeader from '@/components/PageHeader.vue'
import PaginationBar from '@/components/PaginationBar.vue'
import PriorityBadge from '@/components/PriorityBadge.vue'
import StatusBadge from '@/components/StatusBadge.vue'
import TicketDetailDrawer from '@/components/TicketDetailDrawer.vue'
import TicketFormDialog from '@/components/TicketFormDialog.vue'
import { useAuthStore } from '@/stores/auth'
import type {
  FaultType,
  Ticket,
  TicketDetail,
  TicketListParams,
  TicketPriority,
  TicketStatus,
} from '@/types'
import { getErrorMessage } from '@/utils/error'
import { formatDateTime } from '@/utils/format'
import {
  FAULT_TYPES,
  TICKET_PRIORITIES,
  TICKET_STATUSES,
  faultTypeMeta,
  priorityMeta,
  ticketStatusMeta,
} from '@/utils/labels'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const pageSize = 10
const page = ref(1)
const tickets = ref<Ticket[]>([])
const total = ref(0)
const loading = ref(true)
const loadError = ref('')
const refreshing = ref(false)
const panelRef = ref<HTMLElement | null>(null)

const filters = reactive({
  keyword: '',
  status: '' as TicketStatus | '',
  fault_type: '' as FaultType | '',
  priority: '' as TicketPriority | '',
})

const statusCounts = ref<Record<TicketStatus, number>>({
  pending: 0,
  processing: 0,
  resolved: 0,
  closed: 0,
})
const allCount = ref(0)

const canCreate = computed(() => auth.hasPerm('ticket:create'))

const statusTabs = computed(() => [
  {
    value: '' as const,
    label: '全部工单',
    count: allCount.value,
    icon: TicketIcon,
    color: '#5856e8',
  },
  ...TICKET_STATUSES.map((status) => ({
    value: status,
    label: ticketStatusMeta[status].label,
    count: statusCounts.value[status],
    icon: ticketStatusMeta[status].icon,
    color: ticketStatusMeta[status].color,
  })),
])

const activeFilterCount = computed(
  () =>
    [filters.fault_type, filters.priority, filters.keyword.trim()].filter(Boolean).length,
)
const hasAnyFilter = computed(
  () => Boolean(activeFilterCount.value || filters.status),
)
const activeStatusLabel = computed(() =>
  filters.status ? ticketStatusMeta[filters.status].label : '全部状态',
)

const createOpen = ref(false)
const editOpen = ref(false)
const editingTicket = ref<Ticket | null>(null)
const detailOpen = ref(false)
const detailTicketId = ref<number | null>(null)
const detailDrawerRef = ref<InstanceType<typeof TicketDetailDrawer> | null>(null)

function buildParams(targetPage: number): TicketListParams {
  const params: TicketListParams = {
    page: targetPage,
    page_size: pageSize,
  }
  if (filters.status) params.status = filters.status
  if (filters.fault_type) params.fault_type = filters.fault_type
  if (filters.priority) params.priority = filters.priority
  if (filters.keyword.trim()) params.keyword = filters.keyword.trim()
  return params
}

async function loadTickets(targetPage = page.value): Promise<void> {
  loading.value = true
  loadError.value = ''
  try {
    const result = await ticketsApi.list(buildParams(targetPage))
    if (result.list.length === 0 && result.total > 0 && targetPage > 1) {
      const lastPage = Math.max(1, Math.ceil(result.total / pageSize))
      page.value = lastPage
      return loadTickets(lastPage)
    }
    tickets.value = result.list
    total.value = result.total
    page.value = targetPage
  } catch (error) {
    tickets.value = []
    total.value = 0
    loadError.value = getErrorMessage(error, '工单列表加载失败，请稍后重试')
  } finally {
    loading.value = false
  }
}

async function refreshCounts(): Promise<void> {
  const results = await Promise.allSettled(
    TICKET_STATUSES.map((status) =>
      ticketsApi.list({ page: 1, page_size: 1, status }),
    ),
  )
  const next: Record<TicketStatus, number> = {
    pending: 0,
    processing: 0,
    resolved: 0,
    closed: 0,
  }
  let anySuccess = false
  results.forEach((result, index) => {
    const status = TICKET_STATUSES[index]
    if (status && result.status === 'fulfilled') {
      next[status] = result.value.total
      anySuccess = true
    }
  })
  if (anySuccess) {
    statusCounts.value = next
    allCount.value = Object.values(next).reduce((sum, value) => sum + value, 0)
  }
}

async function loadAll(): Promise<void> {
  await Promise.all([loadTickets(page.value), refreshCounts()])
}

async function refreshAll(): Promise<void> {
  if (refreshing.value || loading.value) return
  refreshing.value = true
  try {
    await loadAll()
  } finally {
    refreshing.value = false
  }
}

function applyFilters(): void {
  page.value = 1
  void loadTickets(1)
}

function resetFilters(keepStatus = false): void {
  filters.keyword = ''
  filters.fault_type = ''
  filters.priority = ''
  if (!keepStatus) filters.status = ''
  page.value = 1
  void loadTickets(1)
}

function selectStatus(status: TicketStatus | ''): void {
  if (filters.status === status) return
  filters.status = status
  page.value = 1
  void loadTickets(1)
}

async function changePage(next: number): Promise<void> {
  if (next === page.value || loading.value) return
  await loadTickets(next)
  await nextTick()
  const top = panelRef.value?.getBoundingClientRect().top ?? 0
  window.scrollTo({ top: Math.max(0, top + window.scrollY - 96), behavior: 'smooth' })
}

function openCreate(): void {
  if (!canCreate.value) {
    ElMessage.info('当前账号没有创建工单的权限')
    return
  }
  editingTicket.value = null
  createOpen.value = true
}

function openEdit(ticket: TicketDetail): void {
  editingTicket.value = ticket
  editOpen.value = true
}

function openDetail(id: number): void {
  detailTicketId.value = id
  detailOpen.value = true
}

async function consumeRouteQuery(): Promise<void> {
  if (route.query.create === '1') {
    openCreate()
    await router.replace({ path: '/tickets' })
    return
  }
  const rawId = route.query.ticket
  if (typeof rawId === 'string') {
    const id = Number(rawId)
    if (Number.isInteger(id) && id > 0) {
      openDetail(id)
      await router.replace({ path: '/tickets' })
    }
  }
}

async function onCreateSaved(saved: Ticket): Promise<void> {
  createOpen.value = false
  filters.keyword = ''
  filters.fault_type = ''
  filters.priority = ''
  filters.status = ''
  page.value = 1
  await Promise.all([loadTickets(1), refreshCounts()])
  openDetail(saved.id)
}

async function onEditSaved(): Promise<void> {
  editOpen.value = false
  editingTicket.value = null
  await Promise.all([loadTickets(page.value), refreshCounts()])
  detailDrawerRef.value?.reload()
}

async function onTicketChanged(): Promise<void> {
  await Promise.all([loadTickets(page.value), refreshCounts()])
}

async function onChatTicket(ticket: TicketDetail): Promise<void> {
  await router.push({ path: '/assistant', query: { ticketId: String(ticket.id) } })
}

function assigneeText(id: number | null): string {
  if (!id) return '未分配'
  if (id === auth.user?.id) return `${auth.displayName}（我）`
  return `用户 #${id}`
}

watch(
  () => route.query,
  () => {
    void consumeRouteQuery()
  },
)

onMounted(async () => {
  void consumeRouteQuery()
  await loadAll()
})
</script>

<template>
  <div class="tickets-page">
    <PageHeader
      eyebrow="TICKET DESK"
      title="工单中心"
      description="从受理到闭环，把每一个故障都处理得有条不紊。筛选条件会实时应用到工单列表。"
    >
      <template #actions>
        <button
          type="button"
          class="btn btn-outline"
          :disabled="refreshing || loading"
          aria-label="刷新工单列表"
          @click="refreshAll"
        >
          <RefreshCw :class="{ spinning: refreshing }" />
          刷新
        </button>
        <button v-if="canCreate" type="button" class="btn btn-primary" @click="openCreate">
          <Plus />
          新建工单
        </button>
      </template>
    </PageHeader>

    <div class="status-tabs" role="tablist" aria-label="按状态筛选工单">
      <button
        v-for="tab in statusTabs"
        :key="tab.value || 'all'"
        type="button"
        role="tab"
        class="status-tab"
        :class="{ active: filters.status === tab.value }"
        :style="{ '--tab-color': tab.color }"
        :aria-selected="filters.status === tab.value"
        @click="selectStatus(tab.value)"
      >
        <span class="status-tab-icon"><component :is="tab.icon" /></span>
        <span class="status-tab-copy">
          <small>{{ tab.label }}</small>
          <strong class="num">{{ tab.count }}</strong>
        </span>
        <i v-if="filters.status === tab.value" class="status-tab-active" />
      </button>
    </div>

    <section ref="panelRef" class="card ticket-panel">
      <div class="panel-toolbar">
        <form class="filter-form" role="search" @submit.prevent="applyFilters">
          <div class="input-wrap filter-search">
            <Search />
            <input
              v-model="filters.keyword"
              class="input"
              type="search"
              maxlength="100"
              placeholder="搜索工单标题或故障现象…"
              aria-label="搜索工单标题或故障现象"
            />
            <button
              v-if="filters.keyword"
              type="button"
              class="icon-btn btn-sm input-clear"
              aria-label="清空关键词"
              @click="filters.keyword = ''; applyFilters()"
            >
              <X />
            </button>
          </div>

          <select
            v-model="filters.fault_type"
            class="select filter-select"
            aria-label="按故障类型筛选"
            @change="applyFilters"
          >
            <option value="">全部故障类型</option>
            <option v-for="type in FAULT_TYPES" :key="type" :value="type">
              {{ faultTypeMeta[type].label }}
            </option>
          </select>

          <select
            v-model="filters.priority"
            class="select filter-select filter-select--priority"
            aria-label="按优先级筛选"
            @change="applyFilters"
          >
            <option value="">全部优先级</option>
            <option v-for="priority in TICKET_PRIORITIES" :key="priority" :value="priority">
              {{ priority }} · {{ priorityMeta[priority].label }}
            </option>
          </select>

          <button type="submit" class="btn btn-soft">
            <Search />
            搜索
          </button>

          <button
            v-if="activeFilterCount > 0"
            type="button"
            class="btn btn-ghost filter-reset"
            @click="resetFilters(true)"
          >
            <RotateCcw />
            重置
          </button>
        </form>

        <div class="toolbar-summary">
          <span>{{ activeStatusLabel }}</span>
          <i />
          <strong class="num">{{ total }}</strong> 张工单
        </div>
      </div>

      <div v-if="loadError" class="panel-alert" role="alert">
        <CircleAlert />
        <span>{{ loadError }}</span>
        <button type="button" class="btn btn-sm btn-outline" @click="loadAll">
          <RefreshCw />
          重新加载
        </button>
      </div>

      <template v-if="loading">
        <div class="table-skeleton" aria-label="工单列表加载中">
          <div v-for="row in 6" :key="row" class="skeleton-row">
            <div class="skeleton" style="width: 32%; height: 14px" />
            <div class="skeleton" style="width: 13%; height: 12px" />
            <div class="skeleton" style="width: 9%; height: 22px; border-radius: 99px" />
            <div class="skeleton" style="width: 12%; height: 22px; border-radius: 99px" />
            <div class="skeleton" style="width: 11%; height: 12px" />
          </div>
        </div>
      </template>

      <template v-else-if="tickets.length">
        <div class="data-table-wrap">
          <table class="data-table tickets-table">
            <thead>
              <tr>
                <th>工单</th>
                <th class="col-category">故障类型</th>
                <th class="col-priority">优先级</th>
                <th class="col-status">状态</th>
                <th class="col-assignee">处理人</th>
                <th class="col-created">创建时间</th>
                <th class="col-arrow" aria-label="查看详情" />
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="ticket in tickets"
                :key="ticket.id"
                tabindex="0"
                :aria-label="`查看工单 ${ticket.title}`"
                @click="openDetail(ticket.id)"
                @keyup.enter="openDetail(ticket.id)"
              >
                <td>
                  <div class="cell-title ticket-cell">
                    <span class="ticket-cat-icon" :style="{ color: faultTypeMeta[ticket.fault_type].color, background: `${faultTypeMeta[ticket.fault_type].color}16` }">
                      <component :is="faultTypeMeta[ticket.fault_type].icon" />
                    </span>
                    <span class="ticket-cell-copy">
                      <strong>{{ ticket.title }}</strong>
                      <span>{{ ticket.ticket_no }}</span>
                    </span>
                  </div>
                </td>
                <td class="col-category">
                  <span class="table-category">{{ ticket.fault_type }}</span>
                </td>
                <td class="col-priority">
                  <PriorityBadge :priority="ticket.priority" :show-label="false" />
                </td>
                <td class="col-status">
                  <StatusBadge :status="ticket.status" />
                </td>
                <td class="col-assignee">
                  <span class="assignee-cell" :class="{ unassigned: !ticket.assignee_id }">
                    <i>{{ ticket.assignee_id ? (ticket.assignee_id === auth.user?.id ? auth.initials : 'ID') : '—' }}</i>
                    {{ assigneeText(ticket.assignee_id) }}
                  </span>
                </td>
                <td class="col-created time-cell">{{ formatDateTime(ticket.created_at) }}</td>
                <td class="col-arrow">
                  <span class="row-open"><ChevronRight /></span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>

      <EmptyState
        v-else
        :icon="TicketIcon"
        :title="hasAnyFilter || filters.keyword ? '没有找到匹配的工单' : '还没有工单'"
        :description="
          hasAnyFilter || filters.keyword
            ? '试试更换关键词，或清除筛选条件重新查找。'
            : '当故障发生时，创建一张工单，把处理过程沉淀下来。'
        "
        :action-text="
          hasAnyFilter || filters.keyword
            ? '清空筛选条件'
            : canCreate
              ? '创建第一张工单'
              : undefined
        "
        @action="hasAnyFilter || filters.keyword ? resetFilters() : openCreate()"
      />

      <PaginationBar
        v-if="!loading && tickets.length"
        :page="page"
        :page-size="pageSize"
        :total="total"
        @update:page="changePage"
      />
    </section>

    <TicketFormDialog v-model="createOpen" @saved="onCreateSaved" />
    <TicketFormDialog v-model="editOpen" :ticket="editingTicket" @saved="onEditSaved" />
    <TicketDetailDrawer
      ref="detailDrawerRef"
      v-model="detailOpen"
      :ticket-id="detailTicketId"
      @changed="onTicketChanged"
      @edit="openEdit"
      @chat="onChatTicket"
    />
  </div>
</template>

<style scoped>
.tickets-page {
  display: flex;
  flex-direction: column;
}

.status-tabs {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 10px;
  margin-bottom: 18px;
}

.status-tab {
  position: relative;
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 13px 14px;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.85);
  border-radius: 17px;
  background: rgba(255, 255, 255, 0.68);
  box-shadow: var(--shadow-xs);
  text-align: left;
  transition:
    background 0.2s ease,
    border-color 0.2s ease,
    box-shadow 0.2s ease,
    transform 0.22s var(--ease);
}

.status-tab:hover {
  border-color: color-mix(in srgb, var(--tab-color) 22%, white);
  background: #fff;
  box-shadow: var(--shadow-sm);
  transform: translateY(-2px);
}

.status-tab.active {
  border-color: color-mix(in srgb, var(--tab-color) 34%, white);
  background:
    linear-gradient(135deg, color-mix(in srgb, var(--tab-color) 8%, white), rgba(255, 255, 255, 0.92));
  box-shadow:
    0 16px 32px -24px color-mix(in srgb, var(--tab-color) 55%, transparent),
    inset 0 1px 0 #fff;
}

.status-tab-icon {
  display: inline-flex;
  width: 35px;
  height: 35px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 11px;
  background: color-mix(in srgb, var(--tab-color) 10%, white);
  color: var(--tab-color);
  transition:
    background 0.2s ease,
    color 0.2s ease;
}

.status-tab.active .status-tab-icon {
  background: var(--tab-color);
  box-shadow: 0 8px 16px -8px color-mix(in srgb, var(--tab-color) 60%, transparent);
  color: #fff;
}

.status-tab-icon svg {
  width: 16px;
  height: 16px;
}

.status-tab-copy {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 1px;
  line-height: 1.25;
}

.status-tab-copy small {
  color: var(--muted);
  font-size: 10.5px;
  font-weight: 600;
  white-space: nowrap;
}

.status-tab-copy strong {
  color: var(--ink);
  font-size: 20px;
  font-weight: 780;
  letter-spacing: -0.04em;
}

.status-tab-active {
  position: absolute;
  right: 11px;
  top: 11px;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--tab-color);
  box-shadow: 0 0 0 3px color-mix(in srgb, var(--tab-color) 14%, transparent);
}

.ticket-panel {
  overflow: hidden;
}

.panel-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 18px 20px;
  border-bottom: 1px solid var(--line);
}

.filter-form {
  display: flex;
  min-width: 0;
  flex: 1;
  align-items: center;
  flex-wrap: wrap;
  gap: 9px;
}

.filter-search {
  min-width: 210px;
  flex: 1;
  max-width: 340px;
}

.filter-search .input {
  height: 40px;
  background-color: rgba(250, 251, 255, 0.82);
}

.filter-search .input::-webkit-search-cancel-button {
  display: none;
}

.filter-search .input-clear {
  width: 28px;
  min-height: 28px;
  border-radius: 8px;
}

.filter-search .input-clear svg {
  width: 13px;
  height: 13px;
}

.filter-select {
  width: 142px;
  height: 40px;
  font-size: 12px;
}

.filter-select--priority {
  width: 130px;
}

.filter-form .btn {
  min-height: 40px;
  padding: 0 14px;
  font-size: 12px;
}

.filter-reset {
  color: var(--muted);
}

.toolbar-summary {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 6px;
  color: var(--muted);
  font-size: 11px;
  white-space: nowrap;
}

.toolbar-summary i {
  width: 2px;
  height: 2px;
  border-radius: 50%;
  background: #b9c0d2;
}

.toolbar-summary strong {
  color: var(--ink);
  font-weight: 750;
}

.panel-alert {
  display: flex;
  align-items: center;
  gap: 9px;
  margin: 14px 20px 0;
  padding: 10px 12px;
  border: 1px solid rgba(233, 71, 101, 0.15);
  border-radius: 12px;
  background: rgba(255, 233, 238, 0.68);
  color: #bd2f4b;
  font-size: 12px;
  font-weight: 600;
}

.panel-alert > svg {
  width: 15px;
  height: 15px;
  flex: 0 0 auto;
}

.panel-alert .btn {
  margin-left: auto;
  color: #bd2f4b;
}

.table-skeleton {
  padding: 8px 22px 22px;
}

.skeleton-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 22px;
  padding: 20px 4px;
  border-bottom: 1px solid rgba(18, 29, 71, 0.055);
}

.skeleton-row:last-child {
  border-bottom: 0;
}

.tickets-table {
  min-width: 900px;
}

.tickets-table th {
  padding-top: 16px;
  padding-bottom: 11px;
}

.tickets-table td {
  padding-top: 12px;
  padding-bottom: 12px;
}

.tickets-table tbody tr:focus-visible {
  outline: 2px solid rgba(88, 86, 232, 0.5);
  outline-offset: -2px;
}

.tickets-table .cell-title {
  max-width: 360px;
}

.ticket-cell {
  display: flex;
  align-items: center;
  gap: 10px;
}

.ticket-cat-icon {
  display: inline-flex;
  width: 34px;
  height: 34px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 11px;
}

.ticket-cat-icon svg {
  width: 15px;
  height: 15px;
}

.ticket-cell-copy {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 2px;
}

.ticket-cell-copy strong {
  font-size: 13px;
}

.table-category {
  color: var(--ink-2);
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
}

.assignee-cell {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--ink-2);
  font-size: 11px;
  font-weight: 600;
  white-space: nowrap;
}

.assignee-cell i {
  display: inline-flex;
  width: 24px;
  height: 24px;
  align-items: center;
  justify-content: center;
  border-radius: 8px;
  background: var(--primary-soft);
  color: var(--primary-strong);
  font-size: 8px;
  font-style: normal;
  font-weight: 800;
}

.assignee-cell.unassigned {
  color: var(--muted-2);
  font-weight: 500;
}

.assignee-cell.unassigned i {
  background: #f0f2f7;
  color: var(--muted-2);
}

.time-cell {
  color: var(--muted-2);
  font-size: 11px;
  white-space: nowrap;
}

.col-arrow {
  width: 36px;
  padding-right: 8px;
  padding-left: 4px;
}

.row-open {
  display: inline-flex;
  width: 29px;
  height: 29px;
  align-items: center;
  justify-content: center;
  border-radius: 9px;
  background: transparent;
  color: #b2b8ca;
  transition:
    background 0.2s ease,
    color 0.2s ease,
    transform 0.2s var(--ease);
}

.row-open svg {
  width: 15px;
  height: 15px;
}

.tickets-table tbody tr:hover .row-open {
  background: var(--primary-soft);
  color: var(--primary);
  transform: translateX(2px);
}

.spinning {
  animation: slow-spin 0.9s linear infinite;
}

@media (max-width: 1180px) {
  .col-assignee {
    display: none;
  }

  .tickets-table {
    min-width: 760px;
  }

  .toolbar-summary {
    display: none;
  }
}

@media (max-width: 980px) {
  .status-tabs {
    display: flex;
    overflow-x: auto;
    padding-bottom: 4px;
    scrollbar-width: none;
  }

  .status-tabs::-webkit-scrollbar {
    display: none;
  }

  .status-tab {
    min-width: 150px;
    flex: 1 0 auto;
  }

  .col-category {
    display: none;
  }

  .tickets-table {
    min-width: 620px;
  }
}

@media (max-width: 760px) {
  .panel-toolbar {
    padding: 14px;
  }

  .filter-form {
    display: grid;
    width: 100%;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .filter-search {
    max-width: none;
    grid-column: 1 / -1;
  }

  .filter-select,
  .filter-select--priority {
    width: 100%;
  }

  .filter-form .btn-soft {
    display: none;
  }

  .filter-reset {
    justify-self: start;
    grid-column: 1 / -1;
  }

  .col-created,
  .col-arrow {
    display: none;
  }

  .tickets-table {
    min-width: 0;
  }

  .tickets-table .cell-title {
    max-width: 220px;
  }

  .tickets-table td,
  .tickets-table th {
    padding-right: 9px;
    padding-left: 9px;
  }

  .ticket-cat-icon {
    display: none;
  }
}

@media (max-width: 460px) {
  .col-priority {
    display: none;
  }

  .tickets-table .cell-title {
    max-width: 175px;
  }
}
</style>

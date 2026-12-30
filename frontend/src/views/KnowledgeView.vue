<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  BookOpenText,
  CheckCircle2,
  ChevronRight,
  CircleAlert,
  FileText,
  FileType2,
  LayoutGrid,
  Layers3,
  LibraryBig,
  LoaderCircle,
  Plus,
  RefreshCw,
  RotateCcw,
  Search,
  Trash2,
  TriangleAlert,
  UploadCloud,
  X,
} from 'lucide-vue-next'
import type { Component } from 'vue'

import { knowledgeApi } from '@/api/knowledge'
import EmptyState from '@/components/EmptyState.vue'
import KnowledgeDetailDrawer from '@/components/KnowledgeDetailDrawer.vue'
import KnowledgeFormDialog from '@/components/KnowledgeFormDialog.vue'
import PageHeader from '@/components/PageHeader.vue'
import PaginationBar from '@/components/PaginationBar.vue'
import { useAuthStore } from '@/stores/auth'
import type {
  FaultType,
  KnowledgeDocument,
  KnowledgeListParams,
  VectorStatus,
} from '@/types'
import { getErrorMessage } from '@/utils/error'
import { formatRelative } from '@/utils/format'
import {
  FAULT_TYPES,
  faultTypeMeta,
  vectorStatusMeta,
} from '@/utils/labels'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const pageSize = 9
const page = ref(1)
const documents = ref<KnowledgeDocument[]>([])
const total = ref(0)
const loading = ref(true)
const refreshing = ref(false)
const loadError = ref('')
const panelRef = ref<HTMLElement | null>(null)

const filters = reactive({
  keyword: '',
  category: '' as FaultType | '',
})

const statsLoading = ref(true)
const statsFailed = ref(false)
const statsDocuments = ref<KnowledgeDocument[]>([])
const statsTotal = ref(0)
const cardBusy = ref<{ id: number; action: 'reindex' | 'delete' } | null>(null)

const formOpen = ref(false)
const formInitialTab = ref<'text' | 'file'>('text')
const detailOpen = ref(false)
const detailDocumentId = ref<number | null>(null)

const canWrite = computed(() => auth.hasPerm('knowledge:write'))
const canReindex = computed(() => auth.hasPerm('knowledge:reindex'))
const canDelete = computed(() => auth.hasPerm('knowledge:delete'))

const indexedCount = computed(
  () => statsDocuments.value.filter((doc) => doc.vector_status === 'indexed').length,
)
const failedCount = computed(
  () => statsDocuments.value.filter((doc) => doc.vector_status === 'failed').length,
)
const busyCount = computed(
  () =>
    statsDocuments.value.filter((doc) =>
      ['pending', 'indexing', 'reindexing', 'deleting'].includes(doc.vector_status),
    ).length,
)
const coveredCategories = computed(
  () => new Set(statsDocuments.value.map((doc) => doc.category)).size,
)
const statsSampleNote = computed(() =>
  statsTotal.value > statsDocuments.value.length ? '按最近 100 篇统计' : '全部知识文档',
)
const indexedRate = computed(() => {
  if (!statsDocuments.value.length) return 0
  return Math.round((indexedCount.value / statsDocuments.value.length) * 100)
})

const categoryCounts = computed<Record<FaultType, number>>(() => {
  const counts = Object.fromEntries(FAULT_TYPES.map((type) => [type, 0])) as Record<
    FaultType,
    number
  >
  statsDocuments.value.forEach((doc) => {
    counts[doc.category] = (counts[doc.category] ?? 0) + 1
  })
  return counts
})

const categoryTabs = computed(() => [
  {
    value: '' as const,
    label: '全部',
    count: statsTotal.value,
    icon: LayoutGrid as Component,
    color: '#5856e8',
  },
  ...FAULT_TYPES.map((type) => ({
    value: type,
    label: type,
    count: categoryCounts.value[type],
    icon: faultTypeMeta[type].icon as Component,
    color: faultTypeMeta[type].color || '#5856e8',
  })),
])

const hasFilter = computed(() => Boolean(filters.keyword.trim() || filters.category))
const activeCategoryLabel = computed(() =>
  filters.category ? filters.category : '全部分类',
)

const statCards = computed(() => [
  {
    label: '文档总数',
    value: statsTotal.value,
    icon: LibraryBig,
    tone: 'indigo',
    note: `覆盖 ${coveredCategories.value} 个故障分类`,
  },
  {
    label: '可被 AI 检索',
    value: indexedCount.value,
    icon: CheckCircle2,
    tone: 'teal',
    note: statsDocuments.value.length
      ? `索引就绪率 ${indexedRate.value}%`
      : '等待第一篇知识文档',
  },
  {
    label: '处理中 / 待索引',
    value: busyCount.value,
    icon: LoaderCircle,
    tone: 'sky',
    note: busyCount.value > 0 ? '正在解析与向量化' : '当前没有排队任务',
  },
  {
    label: '索引失败',
    value: failedCount.value,
    icon: TriangleAlert,
    tone: 'rose',
    note: failedCount.value > 0 ? '建议重建索引或重新入库' : '所有任务运行正常',
  },
])

function buildParams(targetPage: number): KnowledgeListParams {
  const params: KnowledgeListParams = {
    page: targetPage,
    page_size: pageSize,
  }
  if (filters.category) params.category = filters.category
  if (filters.keyword.trim()) params.keyword = filters.keyword.trim()
  return params
}

async function loadDocuments(targetPage = page.value): Promise<void> {
  loading.value = true
  loadError.value = ''
  try {
    const result = await knowledgeApi.list(buildParams(targetPage))
    if (result.list.length === 0 && result.total > 0 && targetPage > 1) {
      const lastPage = Math.max(1, Math.ceil(result.total / pageSize))
      page.value = lastPage
      return loadDocuments(lastPage)
    }
    documents.value = result.list
    total.value = result.total
    page.value = targetPage
  } catch (error) {
    documents.value = []
    total.value = 0
    loadError.value = getErrorMessage(error, '知识库加载失败，请稍后重试')
  } finally {
    loading.value = false
  }
}

async function loadStats(): Promise<void> {
  statsLoading.value = true
  statsFailed.value = false
  try {
    const result = await knowledgeApi.list({ page: 1, page_size: 100 })
    statsDocuments.value = result.list
    statsTotal.value = result.total
  } catch {
    statsFailed.value = true
  } finally {
    statsLoading.value = false
  }
}

async function loadAll(): Promise<void> {
  await Promise.all([loadDocuments(page.value), loadStats()])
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
  void loadDocuments(1)
}

function selectCategory(category: FaultType | ''): void {
  if (filters.category === category) return
  filters.category = category
  page.value = 1
  void loadDocuments(1)
}

function resetFilters(keepCategory = false): void {
  filters.keyword = ''
  if (!keepCategory) filters.category = ''
  page.value = 1
  void loadDocuments(1)
}

async function changePage(next: number): Promise<void> {
  if (next === page.value || loading.value) return
  await loadDocuments(next)
  await nextTick()
  const top = panelRef.value?.getBoundingClientRect().top ?? 0
  window.scrollTo({ top: Math.max(0, top + window.scrollY - 96), behavior: 'smooth' })
}

function openCreate(tab: 'text' | 'file'): void {
  if (!canWrite.value) {
    ElMessage.info('当前账号没有向知识库写入文档的权限')
    return
  }
  formInitialTab.value = tab
  formOpen.value = true
}

function openDetail(id: number): void {
  detailDocumentId.value = id
  detailOpen.value = true
}

async function consumeRouteQuery(): Promise<void> {
  if (route.query.create === '1') {
    openCreate(route.query.type === 'file' ? 'file' : 'text')
    await router.replace({ path: '/knowledge' })
    return
  }
  const rawId = route.query.doc
  if (typeof rawId === 'string') {
    const id = Number(rawId)
    if (Number.isInteger(id) && id > 0) {
      openDetail(id)
      await router.replace({ path: '/knowledge' })
    }
  }
}

async function onSaved(saved: KnowledgeDocument): Promise<void> {
  formOpen.value = false
  resetFilters()
  await Promise.all([loadDocuments(1), loadStats()])
  openDetail(saved.id)
}

async function onDetailChanged(): Promise<void> {
  await Promise.all([loadDocuments(page.value), loadStats()])
}

function onDetailDeleted(): void {
  detailDocumentId.value = null
}

async function reindexFromCard(doc: KnowledgeDocument): Promise<void> {
  if (cardBusy.value) return
  try {
    await ElMessageBox.confirm(
      `将重新切分「${doc.title}」并替换已有向量索引，期间文档暂时不可被检索。`,
      '重建知识索引',
      {
        confirmButtonText: '开始重建',
        cancelButtonText: '取消',
        type: 'info',
      },
    )
  } catch {
    return
  }
  cardBusy.value = { id: doc.id, action: 'reindex' }
  try {
    await knowledgeApi.reindex(doc.id)
    ElMessage.success('索引重建完成')
    await Promise.all([loadDocuments(page.value), loadStats()])
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '重建索引失败，请稍后重试'))
    await Promise.all([loadDocuments(page.value), loadStats()])
  } finally {
    cardBusy.value = null
  }
}

async function deleteFromCard(doc: KnowledgeDocument): Promise<void> {
  if (cardBusy.value) return
  try {
    await ElMessageBox.confirm(
      `确认删除「${doc.title}」吗？文档、切分块、向量索引与上传文件都会被清理，且无法恢复。`,
      '删除知识文档',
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
  cardBusy.value = { id: doc.id, action: 'delete' }
  try {
    await knowledgeApi.remove(doc.id)
    ElMessage.success('知识文档已删除')
    await Promise.all([loadDocuments(page.value), loadStats()])
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '删除文档失败，请稍后重试'))
  } finally {
    cardBusy.value = null
  }
}

function docSourceIcon(type: KnowledgeDocument['source_type']): Component {
  if (type === 'pdf') return FileType2
  if (type === 'md' || type === 'txt') return FileText
  return BookOpenText
}

function docTypeLabel(type: KnowledgeDocument['source_type']): string {
  if (type === 'text') return 'TEXT'
  return type.toUpperCase()
}

function isBusyStatus(status: VectorStatus): boolean {
  return ['indexing', 'reindexing', 'deleting'].includes(status)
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
  <div class="knowledge-page">
    <PageHeader
      eyebrow="KNOWLEDGE BASE"
      title="运维知识库"
      description="把经验写成可检索的知识，让 AI 助手在每一次回答时都有据可依。支持在线文本与 Markdown、TXT、PDF 文件。"
    >
      <template #actions>
        <button
          type="button"
          class="btn btn-outline"
          :disabled="refreshing || loading"
          aria-label="刷新知识库"
          @click="refreshAll"
        >
          <RefreshCw :class="{ spinning: refreshing }" />
          刷新
        </button>
        <button v-if="canWrite" type="button" class="btn btn-outline" @click="openCreate('file')">
          <UploadCloud />
          上传文件
        </button>
        <button v-if="canWrite" type="button" class="btn btn-primary" @click="openCreate('text')">
          <Plus />
          新建文档
        </button>
      </template>
    </PageHeader>

    <section class="kb-stats" aria-label="知识库指标">
      <template v-if="statsLoading">
        <div v-for="n in 4" :key="n" class="kb-stat-card kb-stat-card--skeleton">
          <div class="skeleton" style="width: 38px; height: 38px; border-radius: 12px" />
          <div class="skeleton" style="width: 64px; height: 10px; margin-top: 16px" />
          <div class="skeleton" style="width: 72px; height: 27px; margin-top: 8px" />
        </div>
      </template>
      <template v-else>
        <article
          v-for="(stat, index) in statCards"
          :key="stat.label"
          class="kb-stat-card"
          :class="`kb-stat-card--${stat.tone}`"
          :style="{ '--delay': `${index * 55}ms` }"
        >
          <div class="kb-stat-top">
            <span class="kb-stat-icon"><component :is="stat.icon" /></span>
            <small v-if="statsSampleNote">{{ statsSampleNote }}</small>
          </div>
          <p>{{ stat.label }}</p>
          <strong class="num">{{ stat.value }}</strong>
          <span class="kb-stat-note">{{ stat.note }}</span>
        </article>
      </template>
    </section>

    <div v-if="statsFailed" class="kb-inline-alert">
      <CircleAlert />
      概览数据暂时未能加载，不影响查看下方文档列表。
    </div>

    <div class="category-bar" role="tablist" aria-label="按故障分类筛选">
      <button
        v-for="category in categoryTabs"
        :key="category.value || 'all'"
        type="button"
        role="tab"
        class="category-pill"
        :class="{ active: filters.category === category.value }"
        :style="{ '--pill-color': category.color }"
        :aria-selected="filters.category === category.value"
        @click="selectCategory(category.value)"
      >
        <span class="category-pill-icon"><component :is="category.icon" /></span>
        {{ category.label }}
        <em class="num">{{ category.count }}</em>
      </button>
    </div>

    <section ref="panelRef" class="knowledge-panel">
      <div class="kb-toolbar">
        <form class="kb-search" role="search" @submit.prevent="applyFilters">
          <div class="input-wrap">
            <Search />
            <input
              v-model="filters.keyword"
              class="input"
              type="search"
              maxlength="100"
              placeholder="搜索文档标题或关键词…"
              aria-label="搜索知识文档"
            />
            <button
              v-if="filters.keyword"
              type="button"
              class="icon-btn btn-sm input-clear"
              aria-label="清空搜索关键词"
              @click="filters.keyword = ''; applyFilters()"
            >
              <X />
            </button>
          </div>
          <button type="submit" class="btn btn-soft btn-sm">
            <Search />
            搜索
          </button>
          <button
            v-if="hasFilter"
            type="button"
            class="btn btn-ghost btn-sm"
            @click="resetFilters()"
          >
            <RotateCcw />
            清空筛选
          </button>
        </form>
        <span class="kb-summary">
          {{ activeCategoryLabel }}
          <i />
          <strong class="num">{{ total }}</strong> 篇文档
        </span>
      </div>

      <div v-if="loadError" class="kb-alert" role="alert">
        <CircleAlert />
        <span>{{ loadError }}</span>
        <button type="button" class="btn btn-sm btn-outline" @click="loadAll">
          <RefreshCw />
          重新加载
        </button>
      </div>

      <template v-if="loading">
        <div class="kb-grid kb-grid--skeleton" aria-label="知识文档加载中">
          <div v-for="n in 6" :key="n" class="kb-skeleton-card">
            <div class="kb-skeleton-top">
              <div class="skeleton" style="width: 46px; height: 46px; border-radius: 14px" />
              <div class="skeleton" style="width: 64px; height: 22px; border-radius: 99px" />
            </div>
            <div class="skeleton" style="width: 82%; height: 17px; margin-top: 20px" />
            <div class="skeleton" style="width: 54%; height: 17px; margin-top: 8px" />
            <div class="skeleton" style="width: 42%; height: 11px; margin-top: 18px" />
            <div class="skeleton" style="width: 100%; height: 1px; margin-top: 22px" />
            <div class="skeleton" style="width: 60%; height: 11px; margin-top: 16px" />
          </div>
        </div>
      </template>

      <template v-else-if="documents.length">
        <div class="kb-grid">
          <article
            v-for="(doc, index) in documents"
            :key="doc.id"
            class="doc-card"
            role="button"
            tabindex="0"
            :aria-label="`查看文档 ${doc.title}`"
            :style="{
              '--doc-color': faultTypeMeta[doc.category].color,
              '--delay': `${Math.min(index, 8) * 45}ms`,
            }"
            @click="openDetail(doc.id)"
            @keydown.enter.self="openDetail(doc.id)"
          >
            <div class="doc-card-glow" aria-hidden="true" />
            <div class="doc-card-top">
              <span class="doc-type-icon">
                <component :is="docSourceIcon(doc.source_type)" />
                <em>{{ docTypeLabel(doc.source_type) }}</em>
              </span>
              <span
                class="pill vector-pill"
                :class="vectorStatusMeta[doc.vector_status].tone"
              >
                <component
                  :is="vectorStatusMeta[doc.vector_status].icon"
                  :class="{ spinning: isBusyStatus(doc.vector_status) }"
                />
                {{ vectorStatusMeta[doc.vector_status].label }}
              </span>
            </div>

            <h3>{{ doc.title }}</h3>

            <div class="doc-card-tags">
              <span class="doc-category">
                <component :is="faultTypeMeta[doc.category].icon" />
                {{ doc.category }}
              </span>
              <span v-if="doc.version" class="doc-version">{{ doc.version }}</span>
            </div>

            <p class="doc-source-line">
              {{ doc.source || '未填写资料来源' }}
              <template v-if="doc.author"> · {{ doc.author }}</template>
            </p>

            <div class="doc-card-foot">
              <div class="doc-card-meta">
                <span><Layers3 /> {{ doc.chunk_count }} 个分块</span>
                <span><i /> {{ formatRelative(doc.updated_at) }}</span>
              </div>
              <div class="doc-card-actions">
                <button
                  v-if="canReindex"
                  type="button"
                  class="icon-btn doc-action"
                  :disabled="Boolean(cardBusy) || isBusyStatus(doc.vector_status)"
                  title="重建索引"
                  aria-label="重建索引"
                  @click.stop="reindexFromCard(doc)"
                >
                  <LoaderCircle
                    v-if="cardBusy?.id === doc.id && cardBusy?.action === 'reindex'"
                    class="spinning"
                  />
                  <RefreshCw v-else />
                </button>
                <button
                  v-if="canDelete"
                  type="button"
                  class="icon-btn doc-action doc-action--danger"
                  :disabled="Boolean(cardBusy) || isBusyStatus(doc.vector_status)"
                  title="删除文档"
                  aria-label="删除文档"
                  @click.stop="deleteFromCard(doc)"
                >
                  <LoaderCircle
                    v-if="cardBusy?.id === doc.id && cardBusy?.action === 'delete'"
                    class="spinning"
                  />
                  <Trash2 v-else />
                </button>
                <span class="doc-open"><ChevronRight /></span>
              </div>
            </div>
          </article>
        </div>
      </template>

      <EmptyState
        v-else
        :icon="LibraryBig"
        :title="hasFilter ? '没有找到匹配的知识文档' : '知识库还是空的'"
        :description="
          hasFilter
            ? '换一个关键词或分类试试，也可以清空筛选查看全部文档。'
            : '录入第一篇运维手册、故障案例或操作规范，让 AI 助手开始有据可依。'
        "
        :action-text="
          hasFilter ? '清空筛选条件' : canWrite ? '添加第一篇知识文档' : undefined
        "
        @action="hasFilter ? resetFilters() : openCreate('text')"
      />

      <div v-if="!loading && documents.length" class="kb-pagination">
        <PaginationBar
          :page="page"
          :page-size="pageSize"
          :total="total"
          @update:page="changePage"
        />
      </div>
    </section>

    <KnowledgeFormDialog
      v-model="formOpen"
      :initial-tab="formInitialTab"
      @saved="onSaved"
    />
    <KnowledgeDetailDrawer
      v-model="detailOpen"
      :document-id="detailDocumentId"
      @changed="onDetailChanged"
      @deleted="onDetailDeleted"
    />
  </div>
</template>

<style scoped>
.knowledge-page {
  display: flex;
  flex-direction: column;
}

.kb-stats {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 15px;
  margin-bottom: 18px;
}

.kb-stat-card {
  position: relative;
  overflow: hidden;
  min-height: 158px;
  padding: 18px 19px 16px;
  border: 1px solid rgba(255, 255, 255, 0.9);
  border-radius: 21px;
  background:
    linear-gradient(145deg, rgba(255, 255, 255, 0.96), rgba(255, 255, 255, 0.76));
  box-shadow:
    0 16px 44px -30px rgba(20, 30, 80, 0.32),
    inset 0 1px 0 #fff;
  animation: kb-stat-enter 0.5s var(--ease) both;
  animation-delay: var(--delay, 0ms);
  transition:
    transform 0.25s var(--ease),
    box-shadow 0.25s ease;
}

.kb-stat-card:not(.kb-stat-card--skeleton):hover {
  box-shadow:
    0 24px 46px -28px rgba(20, 30, 80, 0.35),
    inset 0 1px 0 #fff;
  transform: translateY(-3px);
}

.kb-stat-card--skeleton {
  animation: none;
}

@keyframes kb-stat-enter {
  from {
    opacity: 0;
    transform: translateY(10px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.kb-stat-card::after {
  position: absolute;
  top: -42px;
  right: -38px;
  width: 112px;
  height: 112px;
  border-radius: 50%;
  background: var(--stat-soft, var(--primary-soft));
  content: '';
  filter: blur(28px);
  opacity: 0.7;
  pointer-events: none;
}

.kb-stat-card--indigo {
  --stat-color: #5b57e8;
  --stat-soft: #eeedff;
}

.kb-stat-card--teal {
  --stat-color: #098f77;
  --stat-soft: #e1f9f2;
}

.kb-stat-card--sky {
  --stat-color: #2389c9;
  --stat-soft: #e5f3ff;
}

.kb-stat-card--rose {
  --stat-color: #d63a57;
  --stat-soft: #ffe9ee;
}

.kb-stat-top {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.kb-stat-icon {
  display: inline-flex;
  width: 38px;
  height: 38px;
  align-items: center;
  justify-content: center;
  border-radius: 12px;
  background: var(--stat-soft);
  color: var(--stat-color);
}

.kb-stat-icon svg {
  width: 18px;
  height: 18px;
}

.kb-stat-top small {
  color: var(--muted-2);
  font-size: 8.5px;
  font-weight: 600;
}

.kb-stat-card > p {
  position: relative;
  z-index: 1;
  margin-top: 13px;
  color: var(--muted);
  font-size: 11px;
  font-weight: 650;
}

.kb-stat-card > strong {
  position: relative;
  z-index: 1;
  display: block;
  margin-top: 1px;
  color: var(--ink);
  font-size: 29px;
  font-weight: 780;
  letter-spacing: -0.05em;
  line-height: 1.2;
}

.kb-stat-note {
  position: relative;
  z-index: 1;
  display: block;
  margin-top: 4px;
  overflow: hidden;
  color: var(--muted-2);
  font-size: 9.5px;
  line-height: 1.5;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kb-inline-alert {
  display: flex;
  align-items: center;
  gap: 7px;
  margin-bottom: 13px;
  padding: 9px 12px;
  border: 1px solid rgba(238, 155, 22, 0.16);
  border-radius: 11px;
  background: rgba(255, 244, 221, 0.65);
  color: #99630c;
  font-size: 11px;
  font-weight: 600;
}

.kb-inline-alert svg {
  width: 14px;
  height: 14px;
  flex: 0 0 auto;
}

.category-bar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 16px;
}

.category-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 9px 6px 7px;
  border: 1px solid rgba(255, 255, 255, 0.88);
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.62);
  box-shadow: var(--shadow-xs);
  color: var(--muted);
  font-size: 11px;
  font-weight: 650;
  white-space: nowrap;
  transition:
    background 0.2s ease,
    border-color 0.2s ease,
    color 0.2s ease,
    transform 0.2s var(--ease),
    box-shadow 0.2s ease;
}

.category-pill:hover {
  border-color: color-mix(in srgb, var(--pill-color) 22%, white);
  background: #fff;
  color: var(--ink-2);
  transform: translateY(-1px);
}

.category-pill.active {
  border-color: color-mix(in srgb, var(--pill-color) 36%, white);
  background: color-mix(in srgb, var(--pill-color) 8%, white);
  box-shadow: 0 10px 20px -18px color-mix(in srgb, var(--pill-color) 55%, transparent);
  color: var(--ink);
}

.category-pill-icon {
  display: inline-flex;
  width: 24px;
  height: 24px;
  align-items: center;
  justify-content: center;
  border-radius: 8px;
  background: color-mix(in srgb, var(--pill-color) 10%, white);
  color: var(--pill-color);
}

.category-pill.active .category-pill-icon {
  background: var(--pill-color);
  color: #fff;
}

.category-pill-icon svg {
  width: 12px;
  height: 12px;
}

.category-pill em {
  display: inline-flex;
  min-width: 19px;
  height: 19px;
  align-items: center;
  justify-content: center;
  margin-left: 1px;
  padding: 0 5px;
  border-radius: 6px;
  background: rgba(18, 29, 71, 0.055);
  color: var(--muted);
  font-size: 9px;
  font-style: normal;
  font-weight: 750;
}

.category-pill.active em {
  background: rgba(255, 255, 255, 0.75);
  color: var(--pill-color);
}

.knowledge-panel {
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.86);
  border-radius: 25px;
  background:
    linear-gradient(145deg, rgba(255, 255, 255, 0.72), rgba(255, 255, 255, 0.5));
  box-shadow:
    0 22px 54px -38px rgba(24, 34, 84, 0.34),
    inset 0 1px 0 rgba(255, 255, 255, 0.9);
  backdrop-filter: blur(18px);
}

.kb-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 16px 18px;
  border-bottom: 1px solid var(--line);
}

.kb-search {
  display: flex;
  min-width: 0;
  flex: 1;
  align-items: center;
  gap: 8px;
}

.kb-search .input-wrap {
  width: min(100%, 360px);
}

.kb-search .input {
  height: 39px;
  background: rgba(250, 251, 255, 0.82);
  font-size: 12px;
}

.kb-search .input::-webkit-search-cancel-button {
  display: none;
}

.kb-search .input-clear {
  width: 27px;
  min-height: 27px;
  border-radius: 8px;
}

.kb-search .input-clear svg {
  width: 12px;
  height: 12px;
}

.kb-search .btn {
  flex: 0 0 auto;
}

.kb-summary {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 6px;
  color: var(--muted);
  font-size: 11px;
  white-space: nowrap;
}

.kb-summary i {
  width: 2px;
  height: 2px;
  border-radius: 50%;
  background: #b9c0d2;
}

.kb-summary strong {
  color: var(--ink);
  font-weight: 750;
}

.kb-alert {
  display: flex;
  align-items: center;
  gap: 9px;
  margin: 14px 18px 0;
  padding: 10px 12px;
  border: 1px solid rgba(233, 71, 101, 0.15);
  border-radius: 12px;
  background: rgba(255, 233, 238, 0.68);
  color: #bd2f4b;
  font-size: 12px;
  font-weight: 600;
}

.kb-alert > svg {
  width: 15px;
  height: 15px;
  flex: 0 0 auto;
}

.kb-alert .btn {
  margin-left: auto;
  color: #bd2f4b;
}

.kb-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
  padding: 18px;
}

.doc-card {
  position: relative;
  display: flex;
  min-width: 0;
  min-height: 224px;
  flex-direction: column;
  overflow: hidden;
  padding: 16px 16px 12px;
  border: 1px solid rgba(255, 255, 255, 0.95);
  border-radius: 19px;
  background:
    linear-gradient(145deg, rgba(255, 255, 255, 0.97), rgba(251, 252, 255, 0.86));
  box-shadow:
    0 14px 34px -28px rgba(20, 30, 80, 0.3),
    inset 0 1px 0 #fff;
  cursor: pointer;
  animation: doc-enter 0.48s var(--ease) both;
  animation-delay: var(--delay, 0ms);
  transition:
    transform 0.28s var(--ease),
    box-shadow 0.28s ease,
    border-color 0.28s ease;
}

@keyframes doc-enter {
  from {
    opacity: 0;
    transform: translateY(10px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.doc-card:hover {
  border-color: color-mix(in srgb, var(--doc-color) 22%, white);
  box-shadow:
    0 28px 48px -30px color-mix(in srgb, var(--doc-color) 42%, rgba(20, 30, 80, 0.3)),
    inset 0 1px 0 #fff;
  transform: translateY(-4px);
}

.doc-card:focus-visible {
  outline: 2px solid rgba(88, 86, 232, 0.55);
  outline-offset: 2px;
}

.doc-card-glow {
  position: absolute;
  top: -60px;
  right: -50px;
  width: 150px;
  height: 150px;
  border-radius: 50%;
  background: var(--doc-color);
  filter: blur(44px);
  opacity: 0.09;
  pointer-events: none;
  transition: opacity 0.28s ease;
}

.doc-card:hover .doc-card-glow {
  opacity: 0.15;
}

.doc-card-top {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.doc-type-icon {
  position: relative;
  display: inline-flex;
  width: 44px;
  height: 44px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 14px;
  background:
    radial-gradient(circle at 25% 15%, rgba(255, 255, 255, 0.34), transparent 40%),
    color-mix(in srgb, var(--doc-color) 84%, #1a2250);
  box-shadow:
    0 12px 22px -14px color-mix(in srgb, var(--doc-color) 66%, transparent),
    inset 0 1px 0 rgba(255, 255, 255, 0.28);
  color: #fff;
}

.doc-type-icon svg {
  width: 20px;
  height: 20px;
}

.doc-type-icon em {
  position: absolute;
  right: -6px;
  bottom: -5px;
  padding: 2px 4px;
  border: 1.5px solid #fff;
  border-radius: 5px;
  background: #fff;
  color: var(--doc-color);
  font-size: 7px;
  font-style: normal;
  font-weight: 800;
  letter-spacing: 0.02em;
  line-height: 1.2;
}

.vector-pill {
  flex: 0 0 auto;
}

.vector-pill .spinning {
  animation: slow-spin 2.8s linear infinite;
}

.doc-card h3 {
  position: relative;
  z-index: 1;
  display: -webkit-box;
  margin-top: 16px;
  overflow: hidden;
  color: var(--ink);
  font-size: 14px;
  font-weight: 750;
  letter-spacing: -0.02em;
  line-height: 1.5;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}

.doc-card-tags {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 9px;
}

.doc-category {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--doc-color);
  font-size: 10px;
  font-weight: 700;
}

.doc-category svg {
  width: 12px;
  height: 12px;
}

.doc-version {
  padding: 1px 6px;
  border-radius: 6px;
  background: #f1f3f8;
  color: var(--muted);
  font-size: 9px;
  font-weight: 650;
}

.doc-source-line {
  margin-top: 8px;
  overflow: hidden;
  color: var(--muted-2);
  font-size: 10px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.doc-card-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-top: auto;
  padding-top: 13px;
  border-top: 1px solid rgba(18, 29, 71, 0.06);
}

.doc-card-meta {
  display: flex;
  min-width: 0;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px 9px;
  color: var(--muted-2);
  font-size: 9px;
}

.doc-card-meta span {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  white-space: nowrap;
}

.doc-card-meta svg {
  width: 11px;
  height: 11px;
}

.doc-card-meta i {
  width: 2px;
  height: 2px;
  border-radius: 50%;
  background: #b9c0d2;
}

.doc-card-actions {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 1px;
}

.doc-action {
  width: 28px;
  height: 28px;
  border-radius: 8px;
  color: #939bb0;
}

.doc-action:hover:not(:disabled) {
  background: var(--primary-soft);
  color: var(--primary);
}

.doc-action--danger:hover:not(:disabled) {
  background: var(--rose-soft);
  color: var(--rose);
}

.doc-action:disabled {
  opacity: 0.35;
}

.doc-action svg {
  width: 14px;
  height: 14px;
}

.doc-open {
  display: inline-flex;
  width: 26px;
  height: 28px;
  align-items: center;
  justify-content: center;
  color: #aeb5c6;
  transition:
    transform 0.22s var(--ease),
    color 0.2s ease;
}

.doc-open svg {
  width: 14px;
  height: 14px;
}

.doc-card:hover .doc-open {
  color: var(--doc-color);
  transform: translateX(2px);
}

.kb-grid--skeleton {
  padding: 18px;
}

.kb-skeleton-card {
  min-height: 224px;
  padding: 16px;
  border: 1px solid rgba(255, 255, 255, 0.9);
  border-radius: 19px;
  background: rgba(255, 255, 255, 0.64);
}

.kb-skeleton-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
}

.kb-pagination {
  border-top: 1px solid var(--line);
}

.spinning {
  animation: slow-spin 0.9s linear infinite;
}

@media (max-width: 1240px) {
  .kb-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 1080px) {
  .kb-stats {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 760px) {
  .kb-stats {
    gap: 10px;
  }

  .kb-stat-card {
    min-height: 144px;
    padding: 15px;
  }

  .kb-stat-card > strong {
    font-size: 26px;
  }

  .category-bar {
    flex-wrap: wrap;
    overflow-x: visible;
    padding-bottom: 0;
  }

  .category-pill {
    flex: 0 0 auto;
  }

  .kb-toolbar {
    align-items: stretch;
    flex-direction: column;
    gap: 10px;
    padding: 14px;
  }

  .kb-search .input-wrap {
    width: 100%;
    flex: 1;
  }

  .kb-summary {
    display: none;
  }

  .kb-grid,
  .kb-grid--skeleton {
    grid-template-columns: 1fr;
    padding: 14px;
  }

  .doc-card {
    min-height: 208px;
  }
}

@media (max-width: 480px) {
  .kb-stats {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .kb-stat-card {
    min-height: 140px;
  }

  .kb-search .btn-ghost {
    display: none;
  }
}

@media (max-width: 350px) {
  .kb-stats {
    grid-template-columns: 1fr;
  }

  .kb-stat-card {
    min-height: 0;
  }
}
</style>

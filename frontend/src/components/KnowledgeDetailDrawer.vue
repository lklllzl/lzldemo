<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import {
  AlignLeft,
  BookOpenText,
  CheckCircle2,
  CircleAlert,
  Clock3,
  FileText,
  FileType2,
  Hash,
  Layers3,
  LoaderCircle,
  RefreshCw,
  Trash2,
} from 'lucide-vue-next'

import { knowledgeApi } from '@/api/knowledge'
import AppDrawer from '@/components/AppDrawer.vue'
import CategoryChip from '@/components/CategoryChip.vue'
import { useAuthStore } from '@/stores/auth'
import type { KnowledgeDocument } from '@/types'
import { getErrorMessage } from '@/utils/error'
import { formatDateTime } from '@/utils/format'
import {
  SOURCE_TYPE_LABEL,
  vectorStatusMeta,
} from '@/utils/labels'

const props = defineProps<{
  modelValue: boolean
  documentId: number | null
}>()

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  changed: []
  deleted: [id: number]
}>()

const auth = useAuthStore()
const document = ref<KnowledgeDocument | null>(null)
const loading = ref(false)
const loadError = ref('')
const actionBusy = ref<'reindex' | 'delete' | ''>('')

const canReindex = computed(() => auth.hasPerm('knowledge:reindex'))
const canDelete = computed(() => auth.hasPerm('knowledge:delete'))
const canManage = computed(() => canReindex.value || canDelete.value)
const meta = computed(() =>
  document.value ? vectorStatusMeta[document.value.vector_status] : null,
)
const isBusyStatus = computed(() =>
  ['indexing', 'reindexing', 'deleting'].includes(document.value?.vector_status ?? ''),
)
const isIndexed = computed(() => document.value?.vector_status === 'indexed')
const sourceIcon = computed(() => {
  const type = document.value?.source_type
  if (type === 'pdf') return FileType2
  if (type === 'md' || type === 'txt') return FileText
  return AlignLeft
})

const statusTitle = computed(() => {
  switch (document.value?.vector_status) {
    case 'indexed':
      return '索引已就绪，可被 AI 检索'
    case 'failed':
      return '索引构建失败'
    case 'pending':
      return '等待构建向量索引'
    case 'indexing':
      return '正在解析并构建索引'
    case 'reindexing':
      return '正在重新构建索引'
    case 'deleting':
      return '正在删除文档与向量'
    default:
      return ''
  }
})

const statusDescription = computed(() => {
  switch (document.value?.vector_status) {
    case 'indexed':
      return `文档已切分为 ${document.value.chunk_count} 个分块并写入向量库，AI 助手现在可以检索到它。`
    case 'failed':
      return document.value.vector_error || '向量索引构建失败，可以尝试重建索引或删除后重新入库。'
    case 'pending':
      return '文档已入库，正在排队等待切分与向量化。'
    case 'indexing':
      return '系统正在解析内容、切分文本并写入向量库。'
    case 'reindexing':
      return '系统正在重新切分并替换旧向量，完成后会自动恢复可检索状态。'
    case 'deleting':
      return '正在同步清理向量索引与文档数据，请稍候。'
    default:
      return ''
  }
})

async function loadDocument(id: number, silent = false): Promise<void> {
  if (!silent) {
    loading.value = true
    loadError.value = ''
    document.value = null
  }
  try {
    const result = await knowledgeApi.get(id)
    if (props.documentId !== id) return
    document.value = result
  } catch (error) {
    if (props.documentId !== id) return
    if (silent) ElMessage.error(getErrorMessage(error, '刷新文档信息失败'))
    else loadError.value = getErrorMessage(error, '文档信息加载失败')
  } finally {
    if (!silent) loading.value = false
  }
}

async function reindex(): Promise<void> {
  if (!document.value || actionBusy.value) return
  try {
    await ElMessageBox.confirm(
      `将重新切分「${document.value.title}」并替换已有向量索引，期间文档暂时不可被检索。`,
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
  actionBusy.value = 'reindex'
  const id = document.value.id
  try {
    const updated = await knowledgeApi.reindex(id)
    if (props.documentId === id) document.value = updated
    ElMessage.success('索引重建完成')
    emit('changed')
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '重建索引失败，请稍后重试'))
    if (props.documentId === id) await loadDocument(id, true)
    emit('changed')
  } finally {
    actionBusy.value = ''
  }
}

async function remove(): Promise<void> {
  if (!document.value || actionBusy.value) return
  const id = document.value.id
  try {
    await ElMessageBox.confirm(
      `确认删除「${document.value.title}」吗？文档、切分块、向量索引与上传文件都会被清理，且无法恢复。`,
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
  actionBusy.value = 'delete'
  try {
    await knowledgeApi.remove(id)
    ElMessage.success('知识文档已删除')
    emit('deleted', id)
    emit('changed')
    emit('update:modelValue', false)
  } catch (error) {
    ElMessage.error(getErrorMessage(error, '删除文档失败，请稍后重试'))
  } finally {
    actionBusy.value = ''
  }
}

defineExpose({
  reload: () => {
    if (props.documentId && props.modelValue) void loadDocument(props.documentId, true)
  },
})

watch(
  () => [props.modelValue, props.documentId] as const,
  ([open, id]) => {
    if (open && id) void loadDocument(id)
  },
)
</script>

<template>
  <AppDrawer
    :model-value="modelValue"
    aria-label="知识文档详情"
    width="min(580px, 100vw)"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div v-if="loading" class="kd-state">
      <div class="skeleton" style="width: 120px; height: 22px" />
      <div class="skeleton" style="width: 80%; height: 32px; margin-top: 20px" />
      <div class="skeleton" style="width: 100%; height: 130px; margin-top: 24px; border-radius: 18px" />
      <div class="skeleton" style="width: 100%; height: 210px; margin-top: 16px; border-radius: 18px" />
    </div>

    <div v-else-if="loadError" class="kd-state kd-error">
      <div class="empty-orb"><CircleAlert /></div>
      <h3>文档信息加载失败</h3>
      <p>{{ loadError }}</p>
      <button
        v-if="documentId"
        type="button"
        class="btn btn-primary"
        @click="loadDocument(documentId)"
      >
        <RefreshCw />
        重新加载
      </button>
    </div>

    <div v-else-if="document" class="kd-content">
      <header class="kd-head">
        <div class="kd-topline">
          <span class="kd-type">
            <component :is="sourceIcon" />
            {{ SOURCE_TYPE_LABEL[document.source_type] }}
          </span>
          <CategoryChip :category="document.category" />
        </div>
        <h2>{{ document.title }}</h2>
        <div class="kd-head-meta">
          <span>文档 #{{ document.id }}</span>
          <i />
          <span><Clock3 /> {{ formatDateTime(document.updated_at) }} 更新</span>
        </div>
      </header>

      <div class="kd-body">
        <section class="vector-card" :class="`vector-card--${document.vector_status}`">
          <span class="vector-icon">
            <LoaderCircle v-if="isBusyStatus" class="spin" />
            <CheckCircle2 v-else-if="isIndexed" />
            <CircleAlert v-else-if="document.vector_status === 'failed'" />
            <Hash v-else />
          </span>
          <div class="vector-copy">
            <small>向量索引状态</small>
            <strong>{{ statusTitle }}</strong>
            <p>{{ statusDescription }}</p>
          </div>
          <span v-if="meta" class="pill" :class="meta.tone">{{ meta.label }}</span>
        </section>

        <section class="kd-stats">
          <div class="kd-stat">
            <span class="kd-stat-icon"><Layers3 /></span>
            <div>
              <strong class="num">{{ document.chunk_count }}</strong>
              <small>切分块数量</small>
            </div>
          </div>
          <div class="kd-stat">
            <span class="kd-stat-icon" style="background: var(--teal-soft); color: #078c72"><BookOpenText /></span>
            <div>
              <strong>{{ SOURCE_TYPE_LABEL[document.source_type] }}</strong>
              <small>来源类型</small>
            </div>
          </div>
          <div class="kd-stat">
            <span class="kd-stat-icon" style="background: var(--amber-soft); color: #b4780d"><CategoryChip :category="document.category" icon-only /></span>
            <div>
              <strong>{{ document.category }}</strong>
              <small>故障分类</small>
            </div>
          </div>
        </section>

        <section class="kd-card">
          <div class="kd-card-head">
            <h3>文档信息</h3>
            <span>基础元数据</span>
          </div>
          <dl class="kd-meta-list">
            <div>
              <dt>资料来源</dt>
              <dd>{{ document.source || '未填写' }}</dd>
            </div>
            <div>
              <dt>版本</dt>
              <dd>{{ document.version || '未填写' }}</dd>
            </div>
            <div>
              <dt>作者 / 维护人</dt>
              <dd>{{ document.author || '未填写' }}</dd>
            </div>
            <div>
              <dt>入库时间</dt>
              <dd>{{ formatDateTime(document.created_at) }}</dd>
            </div>
            <div>
              <dt>最近更新</dt>
              <dd>{{ formatDateTime(document.updated_at) }}</dd>
            </div>
            <div>
              <dt>存储文件</dt>
              <dd class="mono-value">{{ document.source_path || '在线文本，无上传文件' }}</dd>
            </div>
          </dl>
          <div class="hash-row" :title="document.content_hash">
            <Hash />
            <span class="hash-label">内容指纹</span>
            <code>{{ document.content_hash.slice(0, 24) }}…</code>
          </div>
        </section>

        <section v-if="document.vector_error" class="kd-error-detail">
          <CircleAlert />
          <div>
            <strong>向量化错误详情</strong>
            <p>{{ document.vector_error }}</p>
          </div>
        </section>

        <div class="kd-note">
          <BookOpenText />
          <p>
            仅状态为「可被检索」的文档会参与 AI 助手的 RAG 召回；文档被重新切分时，
            旧向量会按文档 ID 批量清理后再写入新向量。
          </p>
        </div>
      </div>

      <footer class="kd-actions">
        <p v-if="canManage">重建索引会重新切分并向量化；删除会同步清理向量库与上传文件。</p>
        <p v-else>当前账号仅可查看知识文档，重建索引或删除需由管理员操作。</p>
        <div v-if="canManage" class="kd-action-buttons">
          <button
            v-if="canReindex"
            type="button"
            class="btn btn-outline"
            :disabled="Boolean(actionBusy) || isBusyStatus"
            @click="reindex"
          >
            <LoaderCircle v-if="actionBusy === 'reindex'" class="spin" />
            <RefreshCw v-else />
            {{ actionBusy === 'reindex' ? '重建中…' : '重建索引' }}
          </button>
          <button
            v-if="canDelete"
            type="button"
            class="btn btn-danger"
            :disabled="Boolean(actionBusy) || isBusyStatus"
            @click="remove"
          >
            <LoaderCircle v-if="actionBusy === 'delete'" class="spin" />
            <Trash2 v-else />
            {{ actionBusy === 'delete' ? '删除中…' : '删除文档' }}
          </button>
        </div>
      </footer>
    </div>
  </AppDrawer>
</template>

<style scoped>
.kd-content {
  display: flex;
  min-height: 100%;
  flex-direction: column;
}

.kd-state {
  display: flex;
  align-items: stretch;
  flex-direction: column;
  padding: 32px 28px;
}

.kd-error {
  min-height: 70%;
  align-items: center;
  justify-content: center;
  text-align: center;
}

.kd-error h3 {
  font-size: 17px;
  font-weight: 750;
}

.kd-error p {
  margin: 7px 0 18px;
  color: var(--muted);
  font-size: 12.5px;
}

.kd-head {
  padding: 30px 68px 20px 30px;
}

.kd-topline {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 9px;
}

.kd-type {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 9px;
  border-radius: 8px;
  background: var(--primary-soft);
  color: var(--primary-strong);
  font-size: 10.5px;
  font-weight: 700;
}

.kd-type svg {
  width: 12px;
  height: 12px;
}

.kd-head h2 {
  margin-top: 13px;
  color: var(--ink);
  font-size: clamp(21px, 2.2vw, 26px);
  font-weight: 770;
  letter-spacing: -0.035em;
  line-height: 1.35;
}

.kd-head-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
  margin-top: 9px;
  color: var(--muted);
  font-size: 10.5px;
}

.kd-head-meta span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.kd-head-meta i {
  width: 2px;
  height: 2px;
  border-radius: 50%;
  background: #b9c0d2;
}

.kd-head-meta svg {
  width: 12px;
  height: 12px;
}

.kd-body {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 14px;
  padding: 0 30px 24px;
}

.vector-card {
  display: flex;
  align-items: flex-start;
  gap: 11px;
  padding: 15px;
  border: 1px solid rgba(88, 86, 232, 0.13);
  border-radius: 18px;
  background:
    radial-gradient(260px 130px at 100% 0%, rgba(104, 96, 246, 0.1), transparent 65%),
    rgba(255, 255, 255, 0.78);
  box-shadow: var(--shadow-xs);
}

.vector-card--indexed {
  border-color: rgba(15, 180, 147, 0.16);
  background:
    radial-gradient(260px 130px at 100% 0%, rgba(30, 195, 168, 0.11), transparent 65%),
    rgba(255, 255, 255, 0.8);
}

.vector-card--failed {
  border-color: rgba(233, 71, 101, 0.18);
  background:
    radial-gradient(260px 130px at 100% 0%, rgba(233, 71, 101, 0.09), transparent 65%),
    rgba(255, 255, 255, 0.8);
}

.vector-icon {
  display: inline-flex;
  width: 36px;
  height: 36px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 11px;
  background: var(--primary-soft);
  color: var(--primary);
}

.vector-card--indexed .vector-icon {
  background: var(--teal-soft);
  color: #078c72;
}

.vector-card--failed .vector-icon {
  background: var(--rose-soft);
  color: #cf3451;
}

.vector-icon svg {
  width: 17px;
  height: 17px;
}

.vector-copy {
  min-width: 0;
  flex: 1;
}

.vector-copy small {
  display: block;
  color: var(--muted-2);
  font-size: 9.5px;
  font-weight: 600;
}

.vector-copy strong {
  display: block;
  margin-top: 2px;
  color: var(--ink);
  font-size: 13px;
  font-weight: 750;
  letter-spacing: -0.01em;
}

.vector-copy p {
  margin-top: 4px;
  color: var(--muted);
  font-size: 11px;
  line-height: 1.7;
  overflow-wrap: anywhere;
}

.vector-card > .pill {
  flex: 0 0 auto;
  margin-top: 3px;
}

.kd-stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 9px;
}

.kd-stat {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 12px;
  border: 1px solid rgba(255, 255, 255, 0.9);
  border-radius: 15px;
  background: rgba(255, 255, 255, 0.7);
  box-shadow: var(--shadow-xs);
}

.kd-stat-icon {
  display: inline-flex;
  width: 32px;
  height: 32px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 10px;
  background: var(--primary-soft);
  color: var(--primary);
}

.kd-stat-icon > svg {
  width: 15px;
  height: 15px;
}

.kd-stat > div {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 1px;
  line-height: 1.35;
}

.kd-stat strong {
  overflow: hidden;
  color: var(--ink);
  font-size: 13px;
  font-weight: 760;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kd-stat small {
  color: var(--muted-2);
  font-size: 9px;
}

.kd-card {
  padding: 18px 19px;
  border: 1px solid rgba(255, 255, 255, 0.9);
  border-radius: 19px;
  background: rgba(255, 255, 255, 0.76);
  box-shadow:
    0 14px 34px -30px rgba(20, 30, 80, 0.32),
    inset 0 1px 0 #fff;
}

.kd-card-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 14px;
}

.kd-card-head h3 {
  color: var(--ink);
  font-size: 13px;
  font-weight: 750;
}

.kd-card-head span {
  color: var(--muted-2);
  font-size: 9.5px;
}

.kd-meta-list {
  display: flex;
  flex-direction: column;
  gap: 0;
  margin: 0;
}

.kd-meta-list > div {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 20px;
  padding: 9px 0;
  border-bottom: 1px solid rgba(18, 29, 71, 0.06);
}

.kd-meta-list > div:last-child {
  border-bottom: 0;
  padding-bottom: 0;
}

.kd-meta-list dt {
  flex: 0 0 auto;
  color: var(--muted-2);
  font-size: 10.5px;
  font-weight: 600;
}

.kd-meta-list dd {
  min-width: 0;
  margin: 0;
  color: var(--ink-2);
  font-size: 11.5px;
  font-weight: 600;
  text-align: right;
  overflow-wrap: anywhere;
}

.kd-meta-list dd.mono-value {
  max-width: 290px;
  overflow: hidden;
  font-family: var(--font-mono);
  font-size: 9.5px;
  font-weight: 500;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.hash-row {
  display: flex;
  min-width: 0;
  align-items: center;
  gap: 6px;
  margin-top: 13px;
  padding: 8px 10px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: #f8f9fd;
  color: var(--muted-2);
}

.hash-row svg {
  width: 12px;
  height: 12px;
  flex: 0 0 auto;
}

.hash-label {
  flex: 0 0 auto;
  font-size: 9.5px;
  font-weight: 600;
}

.hash-row code {
  min-width: 0;
  overflow: hidden;
  color: var(--muted);
  font-family: var(--font-mono);
  font-size: 9px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.kd-error-detail {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  padding: 12px 13px;
  border: 1px solid rgba(233, 71, 101, 0.15);
  border-radius: 13px;
  background: rgba(255, 233, 238, 0.62);
  color: #b92f4a;
}

.kd-error-detail > svg {
  width: 15px;
  height: 15px;
  flex: 0 0 auto;
  margin-top: 2px;
}

.kd-error-detail strong {
  display: block;
  font-size: 11.5px;
  font-weight: 700;
}

.kd-error-detail p {
  margin-top: 2px;
  color: #9f3c50;
  font-size: 10.5px;
  line-height: 1.65;
  overflow-wrap: anywhere;
}

.kd-note {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 4px 4px 0;
  color: var(--muted-2);
  font-size: 10px;
  line-height: 1.7;
}

.kd-note svg {
  width: 13px;
  height: 13px;
  flex: 0 0 auto;
  margin-top: 2px;
  color: var(--primary);
}

.kd-actions {
  position: sticky;
  bottom: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin-top: auto;
  padding: 13px 22px 16px 30px;
  border-top: 1px solid rgba(18, 29, 71, 0.08);
  background: rgba(247, 248, 253, 0.9);
  backdrop-filter: blur(16px);
}

.kd-actions > p {
  min-width: 0;
  flex: 1;
  color: var(--muted-2);
  font-size: 9.5px;
  line-height: 1.55;
}

.kd-action-buttons {
  display: flex;
  flex: 0 0 auto;
  flex-wrap: wrap;
  gap: 8px;
}

.kd-action-buttons .btn {
  min-height: 38px;
  padding: 0 13px;
  font-size: 11.5px;
}

.spin {
  animation: slow-spin 0.9s linear infinite;
}

@media (max-width: 640px) {
  .kd-head {
    padding: 22px 58px 15px 18px;
  }

  .kd-body {
    padding: 0 16px 18px;
  }

  .kd-state {
    padding: 26px 18px;
  }

  .kd-stats {
    grid-template-columns: 1fr;
  }

  .kd-meta-list > div {
    align-items: flex-start;
    flex-direction: column;
    gap: 3px;
  }

  .kd-meta-list dd {
    text-align: left;
  }

  .kd-actions {
    align-items: stretch;
    flex-direction: column;
    padding: 12px 16px 15px;
  }

  .kd-action-buttons .btn {
    flex: 1;
  }
}
</style>

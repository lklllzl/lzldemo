<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import {
  BookOpenText,
  FileText,
  LoaderCircle,
  Sparkles,
  UploadCloud,
  WandSparkles,
  X,
} from 'lucide-vue-next'

import { knowledgeApi } from '@/api/knowledge'
import AppModal from '@/components/AppModal.vue'
import { useAuthStore } from '@/stores/auth'
import type { FaultType, KnowledgeDocument } from '@/types'
import { getErrorMessage } from '@/utils/error'
import { formatFileSize } from '@/utils/format'
import { FAULT_TYPES, faultTypeMeta } from '@/utils/labels'

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    initialTab?: 'text' | 'file'
  }>(),
  { initialTab: 'text' },
)
const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  saved: [document: KnowledgeDocument]
}>()

const auth = useAuthStore()
const activeTab = ref<'text' | 'file'>('text')
const busy = ref(false)
const titleInput = ref<HTMLInputElement | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const dragActive = ref(false)
const formError = ref('')
const fieldErrors = reactive({ title: '', content: '', category: '', file: '' })
const selectedFile = ref<File | null>(null)

const form = reactive({
  title: '',
  category: '网络故障' as FaultType,
  content: '',
  source: '',
  version: '',
  author: '',
})

const MAX_FILE_SIZE = 20 * 1024 * 1024
const ALLOWED_EXTENSIONS = ['md', 'txt', 'pdf']
const busyCopy = computed(() =>
  activeTab.value === 'text'
    ? '正在切分内容并构建向量索引，请稍候…'
    : '正在解析文件并构建向量索引，请稍候…',
)

const contentTemplate = `# 故障名称

## 适用场景
描述该文档适用的系统、环境或用户群体。

## 故障现象
- 用户看到的具体报错或异常表现
- 问题出现的频率与影响范围

## 排查步骤
1. 先确认什么
2. 再检查什么

## 常见原因
- 原因一
- 原因二

## 处理方案
按步骤写明可执行的处理方法，以及验证是否恢复的方式。

## 注意事项
说明回滚方式、升级条件或需要保留的现场信息。`

function resetForm(): void {
  activeTab.value = props.initialTab
  form.title = ''
  form.category = '网络故障'
  form.content = ''
  form.source = ''
  form.version = ''
  form.author = auth.displayName === '访客' ? '' : auth.displayName
  selectedFile.value = null
  dragActive.value = false
  formError.value = ''
  fieldErrors.title = ''
  fieldErrors.content = ''
  fieldErrors.category = ''
  fieldErrors.file = ''
  if (fileInput.value) fileInput.value.value = ''
}

function close(): void {
  if (busy.value) return
  emit('update:modelValue', false)
}

function insertTemplate(): void {
  if (!form.content.trim()) {
    form.content = contentTemplate
  } else {
    form.content = `${form.content.trimEnd()}\n\n${contentTemplate}`
  }
  fieldErrors.content = ''
}

function pickFile(): void {
  fileInput.value?.click()
}

function acceptFile(file: File | null | undefined): void {
  fieldErrors.file = ''
  if (!file) return
  const extension = file.name.split('.').pop()?.toLowerCase() ?? ''
  if (!ALLOWED_EXTENSIONS.includes(extension)) {
    fieldErrors.file = '仅支持 .md、.txt、.pdf 文件'
    selectedFile.value = null
    return
  }
  if (file.size > MAX_FILE_SIZE) {
    fieldErrors.file = '文件不能超过 20 MB'
    selectedFile.value = null
    return
  }
  selectedFile.value = file
  if (!form.title.trim()) {
    form.title = file.name.replace(/\.[^.]+$/, '').slice(0, 200)
  }
}

function onFileChange(event: Event): void {
  const input = event.target as HTMLInputElement
  acceptFile(input.files?.[0])
}

function onDrop(event: DragEvent): void {
  dragActive.value = false
  acceptFile(event.dataTransfer?.files?.[0])
}

function removeFile(): void {
  selectedFile.value = null
  fieldErrors.file = ''
  if (fileInput.value) fileInput.value.value = ''
}

function validate(): boolean {
  fieldErrors.title = ''
  fieldErrors.content = ''
  fieldErrors.category = ''
  fieldErrors.file = ''
  formError.value = ''
  let valid = true
  if (!form.title.trim()) {
    fieldErrors.title = '请填写文档标题'
    valid = false
  }
  if (form.title.length > 200) {
    fieldErrors.title = '标题不能超过 200 个字符'
    valid = false
  }
  if (!form.category) {
    fieldErrors.category = '请选择故障分类'
    valid = false
  }
  if (activeTab.value === 'text' && !form.content.trim()) {
    fieldErrors.content = '请填写文档正文'
    valid = false
  }
  if (activeTab.value === 'file' && !selectedFile.value) {
    fieldErrors.file = '请选择要上传的文件'
    valid = false
  }
  return valid
}

async function submit(): Promise<void> {
  if (busy.value || !validate()) return
  busy.value = true
  try {
    const common = {
      title: form.title.trim(),
      category: form.category,
      source: form.source.trim() || undefined,
      version: form.version.trim() || undefined,
      author: form.author.trim() || undefined,
    }
    let saved: KnowledgeDocument
    if (activeTab.value === 'text') {
      saved = await knowledgeApi.createText({
        ...common,
        content: form.content,
      })
    } else {
      saved = await knowledgeApi.uploadFile({
        ...common,
        file: selectedFile.value as File,
      })
    }
    ElMessage.success('知识文档已入库并完成索引')
    emit('saved', saved)
    emit('update:modelValue', false)
  } catch (error) {
    formError.value = getErrorMessage(error, '知识入库失败，请稍后重试')
  } finally {
    busy.value = false
  }
}

watch(
  () => props.modelValue,
  async (open) => {
    if (!open) return
    resetForm()
    await nextTick()
    titleInput.value?.focus()
  },
)
</script>

<template>
  <AppModal
    :model-value="modelValue"
    title="新增知识文档"
    subtitle="文档会被切分并写入向量索引，索引完成后即可被 AI 检索。"
    size="lg"
    :close-on-backdrop="!busy"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div class="knowledge-form">
      <div class="source-tabs" role="tablist" aria-label="知识来源">
        <button
          type="button"
          role="tab"
          class="source-tab"
          :class="{ active: activeTab === 'text' }"
          :aria-selected="activeTab === 'text'"
          :disabled="busy"
          @click="activeTab = 'text'"
        >
          <span><BookOpenText /></span>
          <div>
            <strong>在线文本</strong>
            <small>直接粘贴 Markdown 或纯文本</small>
          </div>
        </button>
        <button
          type="button"
          role="tab"
          class="source-tab"
          :class="{ active: activeTab === 'file' }"
          :aria-selected="activeTab === 'file'"
          :disabled="busy"
          @click="activeTab = 'file'"
        >
          <span style="background: var(--amber-soft); color: #b8780d"><UploadCloud /></span>
          <div>
            <strong>上传文件</strong>
            <small>支持 Markdown、TXT、PDF</small>
          </div>
        </button>
      </div>

      <div v-if="formError" class="form-alert" role="alert">{{ formError }}</div>

      <div class="form-grid">
        <label class="field form-grid-full">
          <span class="field-label"><span>文档标题 <em>*</em></span></span>
          <input
            ref="titleInput"
            v-model="form.title"
            class="input"
            type="text"
            maxlength="200"
            placeholder="例如：公司 VPN 连接超时排查手册"
          />
          <span v-if="fieldErrors.title" class="field-error">{{ fieldErrors.title }}</span>
        </label>

        <label class="field">
          <span class="field-label"><span>故障分类 <em>*</em></span></span>
          <select v-model="form.category" class="select">
            <option v-for="type in FAULT_TYPES" :key="type" :value="type">
              {{ faultTypeMeta[type].label }}
            </option>
          </select>
          <span v-if="fieldErrors.category" class="field-error">{{ fieldErrors.category }}</span>
        </label>

        <label class="field">
          <span class="field-label">资料来源</span>
          <input
            v-model="form.source"
            class="input"
            type="text"
            maxlength="200"
            placeholder="例如：内部运维手册 / 厂商文档"
          />
        </label>

        <label class="field">
          <span class="field-label">版本</span>
          <input
            v-model="form.version"
            class="input"
            type="text"
            maxlength="20"
            placeholder="例如：v1.0"
          />
        </label>

        <label class="field">
          <span class="field-label">作者</span>
          <input
            v-model="form.author"
            class="input"
            type="text"
            maxlength="100"
            placeholder="文档维护人"
          />
        </label>
      </div>

      <div v-if="activeTab === 'text'" class="field">
        <span class="field-label">
          <span>文档正文 <em>*</em></span>
          <button type="button" class="template-btn" :disabled="busy" @click="insertTemplate">
            <WandSparkles />
            插入故障手册模板
          </button>
        </span>
        <textarea
          v-model="form.content"
          class="textarea content-textarea"
          rows="9"
          maxlength="1000000"
          placeholder="粘贴或编写文档正文。建议包含适用场景、故障现象、排查步骤、常见原因与处理方案…"
        />
        <div class="content-foot">
          <span v-if="fieldErrors.content" class="field-error">{{ fieldErrors.content }}</span>
          <span v-else class="field-hint">
            <Sparkles />
            结构清晰、步骤具体的文档更容易被检索命中。
          </span>
          <span class="field-counter num">{{ form.content.length }} 字符</span>
        </div>
      </div>

      <div v-else class="field">
        <span class="field-label"><span>知识文件 <em>*</em></span></span>
        <input
          ref="fileInput"
          class="file-input"
          type="file"
          accept=".md,.txt,.pdf"
          @change="onFileChange"
        />
        <div
          v-if="!selectedFile"
          class="dropzone"
          :class="{ active: dragActive }"
          role="button"
          tabindex="0"
          @click="pickFile"
          @keydown.enter="pickFile"
          @keydown.space.prevent="pickFile"
          @dragover.prevent="dragActive = true"
          @dragleave.prevent="dragActive = false"
          @drop.prevent="onDrop"
        >
          <span class="dropzone-icon"><UploadCloud /></span>
          <strong>拖拽文件到这里，或点击选择文件</strong>
          <p>支持 Markdown（.md）、纯文本（.txt）与 PDF，单个文件不超过 20 MB。</p>
          <span class="dropzone-types">
            <i>MD</i>
            <i>TXT</i>
            <i>PDF</i>
          </span>
        </div>
        <div v-else class="file-card">
          <span class="file-card-icon"><FileText /></span>
          <div class="file-card-copy">
            <strong>{{ selectedFile.name }}</strong>
            <small>{{ formatFileSize(selectedFile.size) }} · 已选择，等待上传</small>
          </div>
          <button type="button" class="icon-btn" aria-label="移除文件" :disabled="busy" @click="removeFile">
            <X />
          </button>
        </div>
        <span v-if="fieldErrors.file" class="field-error">{{ fieldErrors.file }}</span>
        <span v-else class="field-hint">上传后将展示解析与索引进度，处理期间请保持页面打开。</span>
      </div>

      <div class="form-footnote">
        <Sparkles />
        <span>提交后会立即调用 Embedding 并写入 Milvus，可能需要几秒到几十秒。</span>
      </div>
    </div>

    <template #footer>
      <button type="button" class="btn btn-ghost" :disabled="busy" @click="close">取消</button>
      <button type="button" class="btn btn-primary" :disabled="busy" @click="submit">
        <LoaderCircle v-if="busy" class="spin" />
        <UploadCloud v-else />
        {{ busy ? busyCopy : '开始入库' }}
      </button>
    </template>
  </AppModal>
</template>

<style scoped>
.knowledge-form {
  display: flex;
  flex-direction: column;
  gap: 19px;
}

.source-tabs {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.source-tab {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 11px 12px;
  border: 1px solid var(--line);
  border-radius: 15px;
  background: rgba(250, 251, 255, 0.7);
  text-align: left;
  transition:
    border-color 0.2s ease,
    background 0.2s ease,
    box-shadow 0.2s ease,
    transform 0.2s var(--ease);
}

.source-tab:hover:not(:disabled) {
  border-color: rgba(88, 86, 232, 0.22);
  background: #fff;
  transform: translateY(-1px);
}

.source-tab.active {
  border-color: rgba(88, 86, 232, 0.38);
  background: linear-gradient(135deg, rgba(238, 237, 255, 0.92), rgba(255, 255, 255, 0.95));
  box-shadow: 0 14px 28px -22px rgba(88, 86, 232, 0.52);
}

.source-tab > span {
  display: inline-flex;
  width: 37px;
  height: 37px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 11px;
  background: var(--primary-soft);
  color: var(--primary);
}

.source-tab.active > span {
  background: var(--primary);
  color: #fff;
}

.source-tab > span svg {
  width: 17px;
  height: 17px;
}

.source-tab > div {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 1px;
}

.source-tab strong {
  color: var(--ink-2);
  font-size: 12px;
  font-weight: 700;
}

.source-tab small {
  color: var(--muted-2);
  font-size: 9.5px;
}

.form-alert {
  padding: 10px 12px;
  border: 1px solid rgba(233, 71, 101, 0.16);
  border-radius: 11px;
  background: var(--rose-soft);
  color: #c2314d;
  font-size: 12px;
  font-weight: 600;
  line-height: 1.6;
}

.form-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 14px;
}

.form-grid-full {
  grid-column: 1 / -1;
}

.template-btn {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 8px;
  border-radius: 8px;
  background: var(--primary-softer);
  color: var(--primary-strong);
  font-size: 10px;
  font-weight: 700;
  transition: background 0.18s ease;
}

.template-btn:hover:not(:disabled) {
  background: var(--primary-soft);
}

.template-btn svg {
  width: 12px;
  height: 12px;
}

.content-textarea {
  min-height: 190px;
  font-size: 12.5px;
  line-height: 1.8;
}

.content-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.content-foot .field-hint {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.content-foot .field-hint svg {
  width: 12px;
  height: 12px;
  color: var(--primary);
}

.field-counter {
  flex: 0 0 auto;
  color: var(--muted-2);
  font-size: 10px;
}

.file-input {
  display: none;
}

.dropzone {
  display: flex;
  align-items: center;
  flex-direction: column;
  padding: 30px 20px 25px;
  border: 1.5px dashed rgba(88, 86, 232, 0.24);
  border-radius: 17px;
  background:
    radial-gradient(280px 120px at 50% 0%, rgba(88, 86, 232, 0.06), transparent 70%),
    rgba(250, 251, 255, 0.6);
  text-align: center;
  cursor: pointer;
  transition:
    border-color 0.2s ease,
    background 0.2s ease,
    transform 0.2s var(--ease);
}

.dropzone:hover,
.dropzone.active {
  border-color: var(--primary);
  background:
    radial-gradient(280px 120px at 50% 0%, rgba(88, 86, 232, 0.1), transparent 70%),
    rgba(246, 245, 255, 0.8);
  transform: translateY(-1px);
}

.dropzone-icon {
  display: inline-flex;
  width: 48px;
  height: 48px;
  align-items: center;
  justify-content: center;
  margin-bottom: 11px;
  border-radius: 15px;
  background: #fff;
  box-shadow:
    0 12px 24px -14px rgba(88, 86, 232, 0.45),
    inset 0 1px 0 #fff;
  color: var(--primary);
}

.dropzone-icon svg {
  width: 22px;
  height: 22px;
}

.dropzone strong {
  color: var(--ink-2);
  font-size: 13px;
  font-weight: 700;
}

.dropzone p {
  margin-top: 5px;
  color: var(--muted);
  font-size: 11px;
  line-height: 1.65;
}

.dropzone-types {
  display: flex;
  gap: 6px;
  margin-top: 13px;
}

.dropzone-types i {
  padding: 3px 7px;
  border: 1px solid var(--line);
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.75);
  color: var(--muted);
  font-size: 8.5px;
  font-style: normal;
  font-weight: 800;
  letter-spacing: 0.05em;
}

.file-card {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 13px 13px;
  border: 1px solid rgba(88, 86, 232, 0.16);
  border-radius: 15px;
  background: linear-gradient(135deg, rgba(246, 245, 255, 0.82), rgba(255, 255, 255, 0.86));
}

.file-card-icon,
.file-card > .file-card-icon {
  display: inline-flex;
  width: 39px;
  height: 39px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 12px;
  background: var(--rose-soft);
  color: #d53a57;
}

.file-card-icon svg {
  width: 18px;
  height: 18px;
}

.file-card-copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 2px;
}

.file-card-copy strong {
  overflow: hidden;
  color: var(--ink-2);
  font-size: 12.5px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.file-card-copy small {
  color: var(--muted-2);
  font-size: 10px;
}

.form-footnote {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  padding: 10px 12px;
  border: 1px solid rgba(88, 86, 232, 0.09);
  border-radius: 11px;
  background: rgba(246, 245, 255, 0.56);
  color: var(--muted);
  font-size: 10.5px;
  line-height: 1.65;
}

.form-footnote svg {
  width: 13px;
  height: 13px;
  flex: 0 0 auto;
  margin-top: 2px;
  color: var(--primary);
}

.spin {
  animation: slow-spin 0.9s linear infinite;
}

@media (max-width: 640px) {
  .source-tabs,
  .form-grid {
    grid-template-columns: 1fr;
  }

  .source-tab {
    padding: 10px;
  }
}
</style>

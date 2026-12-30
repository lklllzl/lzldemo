<script setup lang="ts">
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { Check, ChevronDown, FilePenLine, LoaderCircle, Save, Sparkles } from 'lucide-vue-next'

import { ticketsApi } from '@/api/tickets'
import AppModal from '@/components/AppModal.vue'
import { useAuthStore } from '@/stores/auth'
import type {
  FaultType,
  Ticket,
  TicketCreatePayload,
  TicketPriority,
  TicketUpdatePayload,
} from '@/types'
import { getErrorMessage } from '@/utils/error'
import {
  FAULT_TYPES,
  TICKET_PRIORITIES,
  faultTypeMeta,
  priorityMeta,
} from '@/utils/labels'

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    ticket?: Ticket | null
  }>(),
  { ticket: null },
)

const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  saved: [ticket: Ticket]
}>()

const auth = useAuthStore()
const submitting = ref(false)
const titleInput = ref<HTMLInputElement | null>(null)
const formError = ref('')
const errors = reactive({
  title: '',
  description: '',
  assigneeId: '',
})

type AssigneeMode = 'keep' | 'none' | 'me' | 'custom'

const form = reactive({
  title: '',
  description: '',
  fault_type: '网络故障' as FaultType,
  priority: 'P3' as TicketPriority,
  assigneeMode: 'keep' as AssigneeMode,
  assigneeId: '',
  assigneePickerOpen: false,
})

const isEdit = computed(() => Boolean(props.ticket))
const busy = computed(() => submitting.value)

const assigneeLabel = computed(() => {
  if (form.assigneeMode === 'keep') return '保持现有处理人'
  if (form.assigneeMode === 'none') return '暂不分配'
  if (form.assigneeMode === 'me') return `分配给我（${auth.displayName}）`
  return form.assigneeId ? `指定处理人 ID：${form.assigneeId}` : '输入处理人 ID'
})

function resetForm(): void {
  formError.value = ''
  errors.title = ''
  errors.description = ''
  errors.assigneeId = ''
  form.assigneePickerOpen = false
  if (props.ticket) {
    form.title = props.ticket.title
    form.description = props.ticket.description
    form.fault_type = props.ticket.fault_type
    form.priority = props.ticket.priority
    form.assigneeMode = 'keep'
    form.assigneeId = props.ticket.assignee_id ? String(props.ticket.assignee_id) : ''
  } else {
    form.title = ''
    form.description = ''
    form.fault_type = '网络故障'
    form.priority = 'P3'
    form.assigneeMode = 'none'
    form.assigneeId = ''
  }
}

function close(): void {
  if (submitting.value) return
  emit('update:modelValue', false)
}

function validate(): boolean {
  errors.title = ''
  errors.description = ''
  errors.assigneeId = ''
  formError.value = ''
  const title = form.title.trim()
  const description = form.description.trim()
  let valid = true
  if (!title) {
    errors.title = '请填写工单标题'
    valid = false
  } else if (title.length > 200) {
    errors.title = '标题不能超过 200 个字符'
    valid = false
  }
  if (!description) {
    errors.description = '请尽量详细地描述故障现象'
    valid = false
  } else if (description.length < 5) {
    errors.description = '描述太短了，至少补充到 5 个字符'
    valid = false
  }
  if (form.assigneeMode === 'custom') {
    const value = Number(form.assigneeId)
    if (!Number.isInteger(value) || value <= 0) {
      errors.assigneeId = '请输入大于 0 的整数 ID'
      valid = false
    }
  }
  return valid
}

async function submit(): Promise<void> {
  if (submitting.value || !validate()) return
  submitting.value = true
  try {
    const basePayload: TicketCreatePayload = {
      title: form.title.trim(),
      description: form.description.trim(),
      fault_type: form.fault_type,
      priority: form.priority,
    }
    let saved: Ticket
    if (props.ticket) {
      const payload: TicketUpdatePayload = { ...basePayload }
      if (form.assigneeMode === 'none') payload.assignee_id = null
      else if (form.assigneeMode === 'me') payload.assignee_id = auth.user?.id
      else if (form.assigneeMode === 'custom') payload.assignee_id = Number(form.assigneeId)
      saved = await ticketsApi.update(props.ticket.id, payload)
      ElMessage.success('工单已更新')
    } else {
      saved = await ticketsApi.create(basePayload)
      ElMessage.success('工单已创建，等待处理')
    }
    emit('saved', saved)
    emit('update:modelValue', false)
  } catch (error) {
    formError.value = getErrorMessage(error, '保存失败，请稍后重试')
  } finally {
    submitting.value = false
  }
}

watch(
  () => props.modelValue,
  async (open) => {
    if (!open) {
      form.assigneePickerOpen = false
      return
    }
    resetForm()
    await nextTick()
    titleInput.value?.focus()
  },
)
</script>

<template>
  <AppModal
    :model-value="modelValue"
    :title="isEdit ? '编辑工单' : '新建工单'"
    :subtitle="isEdit ? '更新基础信息不会改变工单当前状态。' : '把问题描述清楚，是快速解决它的第一步。'"
    size="lg"
    :close-on-backdrop="!busy"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <form class="ticket-form" novalidate @submit.prevent="submit">
      <div v-if="formError" class="form-alert" role="alert">
        {{ formError }}
      </div>

      <label class="field">
        <span class="field-label"><span>工单标题 <em>*</em></span></span>
        <input
          ref="titleInput"
          v-model="form.title"
          class="input"
          type="text"
          maxlength="200"
          placeholder="用一句话概括问题，例如：公司 VPN 客户端连接超时"
          :aria-invalid="Boolean(errors.title)"
        />
        <span v-if="errors.title" class="field-error">{{ errors.title }}</span>
      </label>

      <div class="field">
        <span class="field-label"><span>故障类型 <em>*</em></span></span>
        <div class="fault-grid" role="radiogroup" aria-label="故障类型">
          <button
            v-for="type in FAULT_TYPES"
            :key="type"
            type="button"
            role="radio"
            class="fault-option"
            :class="{ active: form.fault_type === type }"
            :aria-checked="form.fault_type === type"
            :style="{ '--cat-color': faultTypeMeta[type].color }"
            @click="form.fault_type = type"
          >
            <span class="fault-option-icon">
              <component :is="faultTypeMeta[type].icon" />
            </span>
            <span class="fault-option-copy">
              <strong>{{ type }}</strong>
              <small>{{ faultTypeMeta[type].description }}</small>
            </span>
            <span v-if="form.fault_type === type" class="fault-option-check"><Check /></span>
          </button>
        </div>
      </div>

      <div class="field">
        <span class="field-label">
          <span>工单描述 <em>*</em></span>
          <small class="field-counter num">{{ form.description.length }} / 10000</small>
        </span>
        <textarea
          v-model="form.description"
          class="textarea"
          rows="5"
          maxlength="10000"
          placeholder="请描述故障现象、出现时间、影响范围，以及你已经尝试过的排查步骤…"
          :aria-invalid="Boolean(errors.description)"
        />
        <span v-if="errors.description" class="field-error">{{ errors.description }}</span>
        <span v-else class="field-hint">
          <Sparkles />
          描述越完整，AI 分析给出的原因与步骤就越具体。
        </span>
      </div>

      <div class="field">
        <span class="field-label">优先级</span>
        <div class="priority-grid" role="radiogroup" aria-label="优先级">
          <button
            v-for="priority in TICKET_PRIORITIES"
            :key="priority"
            type="button"
            role="radio"
            class="priority-option"
            :class="[priorityMeta[priority].tone, { active: form.priority === priority }]"
            :aria-checked="form.priority === priority"
            @click="form.priority = priority"
          >
            <strong>{{ priority }}</strong>
            <span>{{ priorityMeta[priority].label }}</span>
            <small>{{ priorityMeta[priority].description }}</small>
          </button>
        </div>
      </div>

      <div v-if="isEdit" class="field assignee-field">
        <span class="field-label">处理人</span>
        <div class="assignee-picker">
          <button
            type="button"
            class="assignee-trigger"
            :aria-expanded="form.assigneePickerOpen"
            @click="form.assigneePickerOpen = !form.assigneePickerOpen"
          >
            <span>{{ assigneeLabel }}</span>
            <ChevronDown :class="{ rotated: form.assigneePickerOpen }" />
          </button>
          <Transition name="fade-slide">
            <div v-if="form.assigneePickerOpen" class="assignee-menu">
              <button type="button" @click="form.assigneeMode = 'keep'; form.assigneePickerOpen = false">
                保持现有处理人
              </button>
              <button type="button" @click="form.assigneeMode = 'none'; form.assigneePickerOpen = false">
                暂不分配
              </button>
              <button type="button" @click="form.assigneeMode = 'me'; form.assigneePickerOpen = false">
                分配给我（{{ auth.displayName }}）
              </button>
              <button type="button" @click="form.assigneeMode = 'custom'; form.assigneePickerOpen = false">
                指定其他处理人 ID
              </button>
            </div>
          </Transition>
        </div>
        <input
          v-if="form.assigneeMode === 'custom'"
          v-model.trim="form.assigneeId"
          class="input"
          type="number"
          min="1"
          placeholder="输入处理人的用户 ID"
        />
        <span v-if="errors.assigneeId" class="field-error">{{ errors.assigneeId }}</span>
        <span class="field-hint">当前后端未提供用户列表接口，指定其他处理人时请填写其用户 ID。</span>
      </div>
    </form>

    <template #footer>
      <button type="button" class="btn btn-ghost" :disabled="busy" @click="close">取消</button>
      <button type="button" class="btn btn-primary" :disabled="busy" @click="submit">
        <LoaderCircle v-if="busy" class="spin" />
        <component :is="isEdit ? Save : FilePenLine" v-else />
        {{ busy ? '正在保存…' : isEdit ? '保存修改' : '创建工单' }}
      </button>
    </template>
  </AppModal>
</template>

<style scoped>
.ticket-form {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.form-alert {
  padding: 10px 12px;
  border: 1px solid rgba(233, 71, 101, 0.16);
  border-radius: 11px;
  background: var(--rose-soft);
  color: #c2314d;
  font-size: 12px;
  font-weight: 600;
}

.field-counter {
  color: var(--muted-2);
  font-size: 10px;
  font-weight: 500;
}

.field-hint {
  display: flex;
  align-items: center;
  gap: 5px;
}

.field-hint svg {
  width: 12px;
  height: 12px;
  color: var(--primary);
}

.fault-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 9px;
}

.fault-option {
  position: relative;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 11px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: rgba(250, 251, 255, 0.7);
  text-align: left;
  transition:
    border-color 0.2s ease,
    background 0.2s ease,
    box-shadow 0.2s ease,
    transform 0.2s var(--ease);
}

.fault-option:hover {
  border-color: rgba(88, 86, 232, 0.2);
  background: #fff;
  transform: translateY(-1px);
}

.fault-option.active {
  border-color: color-mix(in srgb, var(--cat-color) 44%, white);
  background: color-mix(in srgb, var(--cat-color) 5.5%, white);
  box-shadow: 0 10px 24px -18px color-mix(in srgb, var(--cat-color) 55%, transparent);
}

.fault-option-icon {
  display: inline-flex;
  width: 34px;
  height: 34px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 10px;
  background: color-mix(in srgb, var(--cat-color) 10%, white);
  color: var(--cat-color);
  transition: background 0.2s ease;
}

.fault-option.active .fault-option-icon {
  background: var(--cat-color);
  color: #fff;
}

.fault-option-icon svg {
  width: 16px;
  height: 16px;
}

.fault-option-copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 1px;
}

.fault-option-copy strong {
  color: var(--ink-2);
  font-size: 12px;
  font-weight: 700;
}

.fault-option-copy small {
  overflow: hidden;
  color: var(--muted-2);
  font-size: 9px;
  line-height: 1.45;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.fault-option-check {
  display: inline-flex;
  width: 19px;
  height: 19px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: var(--cat-color);
  color: #fff;
}

.fault-option-check svg {
  width: 11px;
  height: 11px;
  stroke-width: 3;
}

.priority-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 8px;
}

.priority-option {
  display: flex;
  align-items: flex-start;
  flex-direction: column;
  gap: 0;
  padding: 10px 11px;
  border: 1px solid var(--line);
  border-radius: 13px;
  background: rgba(250, 251, 255, 0.7);
  text-align: left;
  transition:
    border-color 0.2s ease,
    background 0.2s ease,
    box-shadow 0.2s ease,
    transform 0.2s var(--ease);
}

.priority-option:hover {
  border-color: rgba(88, 86, 232, 0.2);
  background: #fff;
  transform: translateY(-1px);
}

.priority-option > strong {
  font-size: 13px;
  font-weight: 800;
}

.priority-option > span {
  margin-top: 1px;
  font-size: 10.5px;
  font-weight: 700;
}

.priority-option > small {
  margin-top: 3px;
  color: var(--muted-2);
  font-size: 8.5px;
  line-height: 1.45;
}

.priority-option.priority-p1 {
  background: #fff5f7;
  color: #c93350;
}

.priority-option.priority-p2 {
  background: #fff9ef;
  color: #b16c0d;
}

.priority-option.priority-p3 {
  background: #f3faff;
  color: #187ab7;
}

.priority-option.priority-p4 {
  background: #f0fbf8;
  color: #078c72;
}

.priority-option.active {
  border-color: currentColor;
  box-shadow: 0 9px 20px -14px currentColor;
}

.priority-option.active > small {
  color: color-mix(in srgb, currentColor 64%, white);
}

.assignee-field {
  position: relative;
}

.assignee-picker {
  position: relative;
}

.assignee-trigger {
  display: flex;
  width: 100%;
  height: 42px;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 0 13px;
  border: 1px solid var(--line-strong);
  border-radius: 12px;
  background: rgba(250, 251, 255, 0.82);
  color: var(--ink-2);
  font-size: 13px;
  text-align: left;
  transition: border-color 0.2s ease;
}

.assignee-trigger:hover {
  border-color: rgba(88, 86, 232, 0.35);
}

.assignee-trigger svg {
  width: 15px;
  height: 15px;
  color: var(--muted-2);
  transition: transform 0.25s var(--ease);
}

.assignee-trigger svg.rotated {
  transform: rotate(180deg);
}

.assignee-menu {
  position: absolute;
  z-index: 5;
  top: calc(100% + 6px);
  right: 0;
  left: 0;
  padding: 6px;
  border: 1px solid var(--line);
  border-radius: 13px;
  background: #fff;
  box-shadow: var(--shadow-md);
}

.assignee-menu button {
  display: block;
  width: 100%;
  padding: 8px 10px;
  border-radius: 8px;
  background: transparent;
  color: var(--ink-2);
  font-size: 12px;
  font-weight: 600;
  text-align: left;
}

.assignee-menu button:hover {
  background: var(--primary-soft);
  color: var(--primary-strong);
}

.spin {
  animation: slow-spin 0.9s linear infinite;
}

@media (max-width: 640px) {
  .fault-grid {
    grid-template-columns: 1fr;
  }

  .priority-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>

<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import {
  Check,
  CheckCircle2,
  CircleAlert,
  Crown,
  Eye,
  EyeOff,
  Info,
  KeyRound,
  LoaderCircle,
  LockKeyhole,
  ShieldCheck,
  Sparkles,
  UserPlus,
  UserRound,
} from 'lucide-vue-next'

import { authApi } from '@/api/auth'
import PageHeader from '@/components/PageHeader.vue'
import type { UserMe } from '@/types'
import { getErrorMessage } from '@/utils/error'
import { PERMISSION_LABEL, ROLE_LABEL } from '@/utils/labels'

type RoleKey = 'admin' | 'user'

const form = reactive({
  username: '',
  password: '',
  role: 'user' as RoleKey,
})
const showPassword = ref(false)
const submitting = ref(false)
const formError = ref('')
const fieldErrors = reactive({ username: '', password: '' })
const createdAccount = ref<{ username: string; role: RoleKey; permissionCount: number } | null>(null)

const allPermissions = Object.keys(PERMISSION_LABEL)
const userPermissions = [
  'ticket:create',
  'ticket:read',
  'ticket:analyze',
  'knowledge:read',
  'chat:use',
]

const roleCards = computed(() => [
  {
    value: 'admin' as RoleKey,
    label: ROLE_LABEL.admin,
    icon: Crown,
    tone: 'indigo',
    description: '负责系统配置与团队协作，可管理全部工单、知识文档和成员账号。',
    permissions: allPermissions,
    highlight: '完整管理权限',
  },
  {
    value: 'user' as RoleKey,
    label: ROLE_LABEL.user,
    icon: UserRound,
    tone: 'teal',
    description: '适合一线运维与普通成员，可提交和查看自己的工单，并使用 AI 助手。',
    permissions: userPermissions,
    highlight: '日常运维权限',
  },
])

const selectedRoleCopy = computed(
  () => roleCards.value.find((role) => role.value === form.role) ?? roleCards.value[1]!,
)
const passwordBytes = computed(() => new TextEncoder().encode(form.password).length)

function resetFeedback(): void {
  formError.value = ''
  fieldErrors.username = ''
  fieldErrors.password = ''
}

function validate(): boolean {
  resetFeedback()
  let valid = true
  const username = form.username.trim()
  if (!username) {
    fieldErrors.username = '请输入用户名'
    valid = false
  } else if (!/^[A-Za-z0-9_.-]{3,50}$/.test(username)) {
    fieldErrors.username = '用户名需为 3–50 位字母、数字、下划线、点或短横线'
    valid = false
  }
  if (!form.password) {
    fieldErrors.password = '请设置初始密码'
    valid = false
  } else if (form.password.length < 8) {
    fieldErrors.password = '密码至少需要 8 个字符'
    valid = false
  } else if (passwordBytes.value > 72) {
    fieldErrors.password = '密码 UTF-8 编码后不能超过 72 字节，请缩短密码'
    valid = false
  }
  return valid
}

async function submit(): Promise<void> {
  if (submitting.value || !validate()) return
  submitting.value = true
  try {
    const created: UserMe = await authApi.register(
      form.username.trim(),
      form.password,
      form.role,
    )
    createdAccount.value = {
      username: created.username,
      role: form.role,
      permissionCount: created.permissions.length,
    }
    ElMessage.success(`账号 ${created.username} 已创建`)
    form.username = ''
    form.password = ''
    showPassword.value = false
    resetFeedback()
  } catch (error) {
    formError.value = getErrorMessage(error, '创建账号失败，请稍后重试')
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="users-page">
    <PageHeader
      eyebrow="ACCESS CONTROL"
      title="用户管理"
      description="为新成员开通运维账号并分配合适的角色。权限即时生效，遵循最小权限原则，让每个人只看到需要的内容。"
    />

    <div class="users-grid">
      <section class="card user-form-card">
        <div class="uf-head">
          <span class="uf-icon"><UserPlus /></span>
          <div>
            <h2>开通新账号</h2>
            <p>填写基本信息并选择角色，成员即可使用账号登录。</p>
          </div>
        </div>

        <Transition name="fade-slide">
          <div v-if="createdAccount" class="created-banner" role="status">
            <span class="created-check"><CheckCircle2 /></span>
            <div>
              <strong>{{ createdAccount.username }} 已创建成功</strong>
              <p>
                角色：{{ ROLE_LABEL[createdAccount.role] }} · 已授予
                {{ createdAccount.permissionCount }} 项权限
              </p>
            </div>
            <button type="button" class="banner-close" aria-label="关闭提示" @click="createdAccount = null">
              知道了
            </button>
          </div>
        </Transition>

        <div v-if="formError" class="form-alert" role="alert">
          <CircleAlert />
          <span>{{ formError }}</span>
        </div>

        <form class="uf-form" novalidate @submit.prevent="submit">
          <label class="field">
            <span class="field-label"><span>用户名 <em>*</em></span></span>
            <div class="uf-input">
              <UserRound />
              <input
                v-model="form.username"
                type="text"
                name="new-username"
                maxlength="50"
                autocomplete="off"
                placeholder="3–50 位字母、数字、下划线、点或短横线"
                :aria-invalid="Boolean(fieldErrors.username)"
              />
            </div>
            <span v-if="fieldErrors.username" class="field-error">{{ fieldErrors.username }}</span>
            <span v-else class="field-hint">登录时使用，创建后暂不支持在页面中修改。</span>
          </label>

          <label class="field">
            <span class="field-label">
              <span>初始密码 <em>*</em></span>
              <small class="byte-counter" :class="{ over: passwordBytes > 72 }">
                {{ passwordBytes }} / 72 字节
              </small>
            </span>
            <div class="uf-input">
              <LockKeyhole />
              <input
                v-model="form.password"
                :type="showPassword ? 'text' : 'password'"
                name="new-password"
                maxlength="72"
                autocomplete="new-password"
                placeholder="至少 8 个字符，建议包含字母、数字与符号"
                :aria-invalid="Boolean(fieldErrors.password)"
              />
              <button
                type="button"
                class="password-toggle"
                :aria-label="showPassword ? '隐藏密码' : '显示密码'"
                @click="showPassword = !showPassword"
              >
                <EyeOff v-if="showPassword" />
                <Eye v-else />
              </button>
            </div>
            <span v-if="fieldErrors.password" class="field-error">{{ fieldErrors.password }}</span>
            <span v-else class="field-hint">密码不会以明文保存；请通过安全渠道告知成员。</span>
          </label>

          <div class="field">
            <span class="field-label"><span>角色 <em>*</em></span></span>
            <div class="role-switch" role="radiogroup" aria-label="选择角色">
              <button
                v-for="role in roleCards"
                :key="role.value"
                type="button"
                role="radio"
                class="role-option"
                :class="[{ active: form.role === role.value }, `role-option--${role.tone}`]"
                :aria-checked="form.role === role.value"
                @click="form.role = role.value"
              >
                <span class="role-option-icon"><component :is="role.icon" /></span>
                <span class="role-option-copy">
                  <strong>{{ role.label }}</strong>
                  <small>{{ role.highlight }} · {{ role.permissions.length }} 项</small>
                </span>
                <span v-if="form.role === role.value" class="role-option-check"><Check /></span>
              </button>
            </div>
            <span class="field-hint">{{ selectedRoleCopy.description }}</span>
          </div>

          <div class="uf-actions">
            <button type="submit" class="btn btn-primary btn-lg" :disabled="submitting">
              <LoaderCircle v-if="submitting" class="spin" />
              <UserPlus v-else />
              {{ submitting ? '正在创建账号…' : '创建账号' }}
            </button>
            <span class="uf-security"><ShieldCheck /> 密码将经过 bcrypt 哈希后保存</span>
          </div>
        </form>

        <div class="uf-footnote">
          <Info />
          <p>
            账号创建后会立即生效。当前页面用于新成员开通；如需调整已有成员的角色或重置密码，
            请由系统管理员在后续管理能力中处理。
          </p>
        </div>
      </section>

      <aside class="role-side">
        <section class="card role-intro">
          <div class="role-intro-head">
            <span class="ri-icon"><Sparkles /></span>
            <div>
              <h2>角色能力边界</h2>
              <p>按职责分配最小必要权限，降低误操作与越权风险。</p>
            </div>
          </div>

          <div class="role-cards">
            <article
              v-for="role in roleCards"
              :key="role.value"
              class="role-card"
              :class="[`role-card--${role.tone}`, { selected: form.role === role.value }]"
            >
              <header class="role-card-head">
                <span class="role-card-icon"><component :is="role.icon" /></span>
                <div>
                  <h3>{{ role.label }}</h3>
                  <small>{{ role.highlight }}</small>
                </div>
                <strong class="num">{{ role.permissions.length }}<small>项权限</small></strong>
              </header>
              <p class="role-card-desc">{{ role.description }}</p>
              <div class="perm-tags">
                <span
                  v-for="permission in role.permissions"
                  :key="permission"
                  class="perm-tag"
                >
                  {{ PERMISSION_LABEL[permission] || permission }}
                </span>
              </div>
            </article>
          </div>
        </section>

        <section class="security-note">
          <span class="security-note-icon"><KeyRound /></span>
          <div>
            <strong>关于账号安全</strong>
            <p>
              JWT 仅携带用户 ID，权限每次请求从数据库实时读取。账号被禁用或凭据撤销后，
              旧的登录状态将无法继续访问受保护接口。
            </p>
          </div>
        </section>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.users-page {
  display: flex;
  flex-direction: column;
}

.users-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.05fr) minmax(340px, 0.95fr);
  align-items: start;
  gap: 20px;
}

.user-form-card {
  padding: 26px 26px 24px;
}

.uf-head {
  display: flex;
  align-items: center;
  gap: 12px;
}

.uf-icon {
  display: inline-flex;
  width: 42px;
  height: 42px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 13px;
  background: linear-gradient(140deg, #6d68f6, #514ddf);
  box-shadow: 0 12px 24px -12px rgba(80, 78, 225, 0.65);
  color: #fff;
}

.uf-head .uf-icon {
  background: linear-gradient(140deg, #6d68f6, #514ddf);
}

.uf-icon svg {
  width: 20px;
  height: 20px;
}

.uf-head h2 {
  color: var(--ink);
  font-size: 18px;
  font-weight: 770;
  letter-spacing: -0.03em;
}

.uf-head p {
  margin-top: 3px;
  color: var(--muted);
  font-size: 11.5px;
  line-height: 1.6;
}

.created-banner {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 18px;
  padding: 11px 12px;
  border: 1px solid rgba(15, 180, 147, 0.16);
  border-radius: 13px;
  background: linear-gradient(100deg, rgba(226, 249, 243, 0.85), rgba(255, 255, 255, 0.72));
}

.created-check {
  display: inline-flex;
  width: 31px;
  height: 31px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 9px;
  background: var(--teal);
  color: #fff;
}

.created-check svg {
  width: 16px;
  height: 16px;
}

.created-banner > div {
  min-width: 0;
  flex: 1;
}

.created-banner strong {
  display: block;
  color: #076f5c;
  font-size: 12px;
  font-weight: 750;
}

.created-banner p {
  margin-top: 1px;
  color: #3c8679;
  font-size: 10px;
  line-height: 1.5;
}

.banner-close {
  flex: 0 0 auto;
  padding: 5px 8px;
  border-radius: 8px;
  background: rgba(255, 255, 255, 0.8);
  color: #087e69;
  font-size: 10px;
  font-weight: 700;
}

.form-alert {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin-top: 17px;
  padding: 10px 12px;
  border: 1px solid rgba(233, 71, 101, 0.16);
  border-radius: 12px;
  background: var(--rose-soft);
  color: #c0304c;
  font-size: 11.5px;
  font-weight: 600;
  line-height: 1.6;
}

.form-alert svg {
  width: 15px;
  height: 15px;
  flex: 0 0 auto;
  margin-top: 2px;
}

.uf-form {
  display: flex;
  flex-direction: column;
  gap: 19px;
  margin-top: 24px;
}

.uf-form .field {
  gap: 8px;
}

.byte-counter {
  color: var(--muted-2);
  font-size: 9px;
  font-weight: 500;
}

.byte-counter.over {
  color: var(--rose);
  font-weight: 700;
}

.uf-input {
  position: relative;
  display: flex;
  align-items: center;
}

.uf-input > svg {
  position: absolute;
  left: 13px;
  width: 16px;
  height: 16px;
  color: #949cb3;
  pointer-events: none;
  transition: color 0.2s ease;
}

.uf-input input {
  width: 100%;
  height: 44px;
  padding: 0 44px 0 40px;
  border: 1px solid var(--line-strong);
  border-radius: 12px;
  background: rgba(250, 251, 255, 0.82);
  color: var(--ink);
  font-size: 13px;
  outline: none;
  transition:
    border-color 0.2s ease,
    box-shadow 0.2s ease,
    background 0.2s ease;
}

.uf-input input::placeholder {
  color: #a2a9bd;
  font-size: 12px;
}

.uf-input input:hover {
  border-color: rgba(88, 86, 232, 0.28);
}

.uf-input input:focus {
  border-color: rgba(88, 86, 232, 0.68);
  background: #fff;
  box-shadow: 0 0 0 4px rgba(88, 86, 232, 0.09);
}

.uf-input:focus-within > svg {
  color: var(--primary);
}

.password-toggle {
  position: absolute;
  right: 6px;
  display: inline-flex;
  width: 33px;
  height: 33px;
  align-items: center;
  justify-content: center;
  border-radius: 9px;
  background: transparent;
  color: #9098b0;
}

.password-toggle:hover {
  background: var(--primary-soft);
  color: var(--primary);
}

.password-toggle svg {
  width: 16px;
  height: 16px;
}

.role-switch {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 9px;
}

.role-option {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 11px;
  border: 1px solid var(--line);
  border-radius: 14px;
  background: rgba(250, 251, 255, 0.72);
  text-align: left;
  transition:
    border-color 0.2s ease,
    background 0.2s ease,
    box-shadow 0.2s ease,
    transform 0.2s var(--ease);
}

.role-option:hover {
  border-color: rgba(88, 86, 232, 0.22);
  background: #fff;
  transform: translateY(-1px);
}

.role-option.active {
  border-color: rgba(88, 86, 232, 0.42);
  background: linear-gradient(135deg, rgba(238, 237, 255, 0.82), rgba(255, 255, 255, 0.94));
  box-shadow: 0 13px 26px -20px rgba(88, 86, 232, 0.52);
}

.role-option--teal.active {
  border-color: rgba(15, 180, 147, 0.4);
  background: linear-gradient(135deg, rgba(226, 249, 243, 0.82), rgba(255, 255, 255, 0.94));
  box-shadow: 0 13px 26px -20px rgba(15, 180, 147, 0.52);
}

.role-option-icon {
  display: inline-flex;
  width: 34px;
  height: 34px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 10px;
  background: var(--primary-soft);
  color: var(--primary);
}

.role-option--teal .role-option-icon {
  background: var(--teal-soft);
  color: #078c72;
}

.role-option.active .role-option-icon {
  background: var(--primary);
  color: #fff;
}

.role-option--teal.active .role-option-icon {
  background: var(--teal);
  color: #fff;
}

.role-option-icon svg {
  width: 16px;
  height: 16px;
}

.role-option-copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 1px;
  line-height: 1.35;
}

.role-option-copy strong {
  color: var(--ink-2);
  font-size: 12px;
  font-weight: 700;
}

.role-option-copy small {
  color: var(--muted-2);
  font-size: 8.5px;
}

.role-option-check {
  display: inline-flex;
  width: 18px;
  height: 18px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 50%;
  background: var(--primary);
  color: #fff;
}

.role-option--teal .role-option-check {
  background: var(--teal);
}

.role-option-check svg {
  width: 10px;
  height: 10px;
  stroke-width: 3;
}

.uf-actions {
  display: flex;
  align-items: center;
  gap: 14px;
  margin-top: 2px;
}

.uf-actions .btn-primary {
  min-width: 150px;
}

.uf-security {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: var(--muted-2);
  font-size: 9px;
  line-height: 1.5;
}

.uf-security svg {
  width: 12px;
  height: 12px;
  flex: 0 0 auto;
  color: var(--teal);
}

.uf-footnote {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  margin-top: 23px;
  padding-top: 17px;
  border-top: 1px solid var(--line);
  color: var(--muted-2);
  font-size: 10px;
  line-height: 1.75;
}

.uf-footnote svg {
  width: 13px;
  height: 13px;
  flex: 0 0 auto;
  margin-top: 2px;
  color: var(--primary);
}

.role-side {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 14px;
}

.role-intro {
  padding: 24px 23px 22px;
}

.role-intro-head {
  display: flex;
  align-items: center;
  gap: 11px;
}

.ri-icon {
  display: inline-flex;
  width: 39px;
  height: 39px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 12px;
  background: linear-gradient(140deg, var(--primary-soft), var(--teal-soft));
  color: var(--primary);
}

.ri-icon svg {
  width: 18px;
  height: 18px;
}

.role-intro-head h2 {
  color: var(--ink);
  font-size: 16px;
  font-weight: 760;
  letter-spacing: -0.025em;
}

.role-intro-head p {
  margin-top: 2px;
  color: var(--muted);
  font-size: 10.5px;
  line-height: 1.55;
}

.role-cards {
  display: flex;
  flex-direction: column;
  gap: 11px;
  margin-top: 19px;
}

.role-card {
  padding: 14px;
  border: 1px solid var(--line);
  border-radius: 17px;
  background: rgba(251, 252, 255, 0.7);
  transition:
    border-color 0.2s ease,
    box-shadow 0.2s ease,
    background 0.2s ease;
}

.role-card.selected {
  border-color: rgba(88, 86, 232, 0.2);
  background: linear-gradient(140deg, rgba(247, 246, 255, 0.85), rgba(255, 255, 255, 0.82));
  box-shadow: 0 15px 32px -26px rgba(88, 86, 232, 0.4);
}

.role-card--teal.selected {
  border-color: rgba(15, 180, 147, 0.2);
  background: linear-gradient(140deg, rgba(241, 252, 249, 0.85), rgba(255, 255, 255, 0.82));
  box-shadow: 0 15px 32px -26px rgba(15, 180, 147, 0.4);
}

.role-card-head {
  display: flex;
  align-items: center;
  gap: 9px;
}

.role-card-icon {
  display: inline-flex;
  width: 33px;
  height: 33px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 10px;
  background: var(--primary-soft);
  color: var(--primary);
}

.role-card--teal .role-card-icon {
  background: var(--teal-soft);
  color: #078c72;
}

.role-card-icon svg {
  width: 16px;
  height: 16px;
}

.role-card-head > div {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 1px;
  line-height: 1.3;
}

.role-card-head h3 {
  color: var(--ink);
  font-size: 12.5px;
  font-weight: 750;
}

.role-card-head small {
  color: var(--muted-2);
  font-size: 9px;
}

.role-card-head > strong {
  display: inline-flex;
  align-items: baseline;
  gap: 2px;
  color: var(--primary);
  font-size: 18px;
  font-weight: 780;
  letter-spacing: -0.04em;
  white-space: nowrap;
}

.role-card--teal .role-card-head > strong {
  color: #078c72;
}

.role-card-head > strong small {
  color: var(--muted-2);
  font-size: 8.5px;
  font-weight: 500;
  letter-spacing: 0;
}

.role-card-desc {
  margin-top: 10px;
  color: var(--muted);
  font-size: 10.5px;
  line-height: 1.7;
}

.perm-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 11px;
}

.perm-tag {
  padding: 3px 7px;
  border: 1px solid rgba(18, 29, 71, 0.055);
  border-radius: 7px;
  background: rgba(255, 255, 255, 0.76);
  color: var(--muted);
  font-size: 8.5px;
  font-weight: 600;
}

.role-card--teal .perm-tag {
  color: #53766e;
}

.security-note {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 15px 16px;
  border: 1px dashed rgba(88, 86, 232, 0.17);
  border-radius: 17px;
  background: rgba(246, 245, 255, 0.45);
}

.security-note-icon {
  display: inline-flex;
  width: 30px;
  height: 30px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 9px;
  background: rgba(255, 255, 255, 0.82);
  box-shadow: var(--shadow-xs);
  color: var(--primary);
}

.security-note-icon svg {
  width: 14px;
  height: 14px;
}

.security-note strong {
  display: block;
  color: var(--ink-2);
  font-size: 11px;
  font-weight: 700;
}

.security-note p {
  margin-top: 3px;
  color: var(--muted);
  font-size: 10px;
  line-height: 1.75;
}

.spin {
  animation: slow-spin 0.9s linear infinite;
}

@media (max-width: 1100px) {
  .users-grid {
    grid-template-columns: 1fr;
  }

  .role-cards {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .user-form-card {
    padding: 20px 17px 19px;
  }

  .role-intro {
    padding: 20px 17px 18px;
  }

  .role-cards {
    grid-template-columns: 1fr;
  }

  .role-switch {
    grid-template-columns: 1fr;
  }

  .uf-actions {
    align-items: stretch;
    flex-direction: column;
  }

  .uf-actions .btn-primary {
    width: 100%;
  }

  .uf-security {
    justify-content: center;
  }
}
</style>

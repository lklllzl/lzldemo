<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  ArrowRight,
  CheckCircle2,
  CircleAlert,
  Eye,
  EyeOff,
  Info,
  KeyRound,
  LoaderCircle,
  LockKeyhole,
  ShieldCheck,
  Sparkles,
  UserRound,
} from 'lucide-vue-next'

import BrandMark from '@/components/BrandMark.vue'
import { useAuthStore } from '@/stores/auth'
import { getErrorMessage } from '@/utils/error'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()

const username = ref('')
const password = ref('')
const showPassword = ref(false)
const loading = ref(false)
const formError = ref('')
const usernameInput = ref<HTMLInputElement | null>(null)

const isLocalDemo = computed(
  () => ['localhost', '127.0.0.1'].includes(window.location.hostname),
)

const redirectTarget = computed(() => {
  const value = route.query.redirect
  if (typeof value === 'string' && value.startsWith('/') && !value.startsWith('//')) {
    return value
  }
  return '/dashboard'
})

function fillDemo(): void {
  username.value = 'admin'
  password.value = 'Admin@123456'
  formError.value = ''
}

async function submit(): Promise<void> {
  if (loading.value) return
  formError.value = ''
  if (!username.value.trim()) {
    formError.value = '请输入用户名'
    usernameInput.value?.focus()
    return
  }
  if (!password.value) {
    formError.value = '请输入登录密码'
    return
  }
  loading.value = true
  try {
    await auth.login(username.value, password.value)
    ElMessage.success(`欢迎回来，${auth.displayName}`)
    await router.replace(redirectTarget.value)
  } catch (error) {
    formError.value = getErrorMessage(error, '登录失败，请检查账号和密码')
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  if (route.query.expired === '1') {
    ElMessage.info('登录已过期，请重新登录')
  }
  usernameInput.value?.focus()
})
</script>

<template>
  <div class="login-page">
    <section class="login-showcase">
      <div class="showcase-noise" aria-hidden="true" />
      <div class="showcase-glow showcase-glow--one" aria-hidden="true" />
      <div class="showcase-glow showcase-glow--two" aria-hidden="true" />
      <div class="showcase-grid" aria-hidden="true" />

      <header class="showcase-top">
        <BrandMark tone="light" subtitle="INTELLIGENT IT OPERATIONS" />
        <span class="showcase-edition">OPS · 2026</span>
      </header>

      <div class="showcase-content">
        <div class="showcase-copy">
          <span class="showcase-eyebrow">
            <i />
            AI-POWERED SERVICE DESK
          </span>
          <h1>让每一次故障，<br /><span>都有迹可循。</span></h1>
          <p>
            把知识库、工单与 AI 助手放进同一个工作空间，<br class="desktop-break" />
            让运维响应更快、更准、更从容。
          </p>
        </div>

        <div class="showcase-visual" aria-hidden="true">
          <div class="visual-orbit visual-orbit--outer" />
          <div class="visual-orbit visual-orbit--middle" />
          <div class="visual-orbit visual-orbit--inner" />
          <span class="orbit-dot orbit-dot--one" />
          <span class="orbit-dot orbit-dot--two" />
          <div class="visual-core">
            <div class="visual-core-inner">
              <Sparkles />
            </div>
          </div>
          <div class="visual-axis visual-axis--x" />
          <div class="visual-axis visual-axis--y" />

          <div class="float-card float-card--knowledge">
            <span class="float-icon float-icon--mint"><ShieldCheck /></span>
            <div>
              <small>知识检索</small>
              <strong>命中 3 条参考资料</strong>
            </div>
            <span class="float-tag">RAG</span>
          </div>

          <div class="float-card float-card--answer">
            <div class="float-answer-head">
              <span class="float-icon float-icon--violet"><Sparkles /></span>
              <div>
                <small>AI 助手</small>
                <strong>正在生成排查建议</strong>
              </div>
            </div>
            <div class="typing-lines">
              <span style="width: 92%" />
              <span style="width: 74%" />
              <span style="width: 48%" />
            </div>
          </div>

          <div class="float-card float-card--ticket">
            <span class="float-icon float-icon--success"><CheckCircle2 /></span>
            <div>
              <small>工单流转</small>
              <strong>已解决并归档</strong>
            </div>
          </div>
        </div>
      </div>

      <div class="showcase-metrics">
        <div class="metric-item">
          <strong>6<span>类</span></strong>
          <p>典型故障场景<br />沉淀为可检索知识</p>
        </div>
        <div class="metric-divider" />
        <div class="metric-item">
          <strong>3<span>个</span></strong>
          <p>Agent 工具<br />连接知识、工单与历史</p>
        </div>
        <div class="metric-divider" />
        <div class="metric-item">
          <strong>SSE<span>·</span></strong>
          <p>实时流式响应<br />看见每一步思考过程</p>
        </div>
      </div>

      <footer class="showcase-footer">
        <span>© 2026 Aurora Ops</span>
        <span>智能运维工作台</span>
      </footer>
    </section>

    <section class="login-panel">
      <div class="login-panel-glow" aria-hidden="true" />
      <div class="login-form-wrap">
        <div class="mobile-brand">
          <BrandMark tone="dark" />
        </div>

        <div class="login-welcome">
          <span class="eyebrow">WELCOME BACK</span>
          <h2>登录你的工作空间</h2>
          <p>使用运维账号继续，今天也从容应对每一个告警。</p>
        </div>

        <Transition name="alert">
          <div v-if="formError" class="login-alert" role="alert">
            <CircleAlert />
            <span>{{ formError }}</span>
          </div>
        </Transition>

        <form class="login-form" novalidate @submit.prevent="submit">
          <label class="field">
            <span class="field-label">用户名</span>
            <div class="login-input">
              <UserRound />
              <input
                ref="usernameInput"
                v-model="username"
                type="text"
                name="username"
                placeholder="请输入用户名"
                autocomplete="username"
                maxlength="50"
              />
            </div>
          </label>

          <label class="field">
            <span class="field-label">登录密码</span>
            <div class="login-input">
              <LockKeyhole />
              <input
                v-model="password"
                :type="showPassword ? 'text' : 'password'"
                name="password"
                placeholder="请输入登录密码"
                autocomplete="current-password"
                maxlength="200"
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
          </label>

          <div class="login-between">
            <span><KeyRound /> 登录状态将安全保存在本机</span>
          </div>

          <button type="submit" class="login-submit" :disabled="loading">
            <LoaderCircle v-if="loading" class="spin" />
            <span>{{ loading ? '正在验证身份…' : '进入工作台' }}</span>
            <ArrowRight v-if="!loading" />
          </button>
        </form>

        <div v-if="isLocalDemo" class="demo-box">
          <span class="demo-icon"><Info /></span>
          <div class="demo-copy">
            <small>本地开发环境 · 演示账号</small>
            <p><code>admin</code><span>/</span><code>Admin@123456</code></p>
          </div>
          <button type="button" class="demo-fill" @click="fillDemo">一键填入</button>
        </div>

        <div class="login-assurance">
          <span><ShieldCheck /> JWT 鉴权</span>
          <i />
          <span>按角色隔离权限</span>
          <i />
          <span>凭据不写入日志</span>
        </div>
      </div>

      <footer class="login-panel-footer">
        遇到登录问题？请联系你的 IT 运维管理员
      </footer>
    </section>
  </div>
</template>

<style scoped>
.login-page {
  display: grid;
  min-height: 100vh;
  min-height: 100dvh;
  grid-template-columns: minmax(0, 1.12fr) minmax(420px, 0.88fr);
  background: #f6f7fc;
}

.login-showcase {
  position: relative;
  display: flex;
  min-height: 100dvh;
  flex-direction: column;
  overflow: hidden;
  padding: clamp(30px, 4vw, 56px) clamp(32px, 5vw, 78px) 32px;
  background:
    radial-gradient(1000px 700px at 82% 20%, rgba(85, 79, 227, 0.32), transparent 56%),
    radial-gradient(680px 560px at 8% 88%, rgba(22, 190, 170, 0.17), transparent 62%),
    linear-gradient(145deg, #0a1029 0%, #0d1434 46%, #10173a 100%);
  color: #fff;
}

.showcase-noise {
  position: absolute;
  inset: 0;
  opacity: 0.05;
  background-image: url("data:image/svg+xml,%3Csvg viewBox='0 0 160 160' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.85' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)'/%3E%3C/svg%3E");
  pointer-events: none;
}

.showcase-grid {
  position: absolute;
  inset: 0;
  background-image:
    linear-gradient(rgba(255, 255, 255, 0.035) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.035) 1px, transparent 1px);
  background-size: 58px 58px;
  mask-image: radial-gradient(circle at 62% 48%, #000 0%, transparent 72%);
  pointer-events: none;
}

.showcase-glow {
  position: absolute;
  border-radius: 50%;
  filter: blur(90px);
  pointer-events: none;
}

.showcase-glow--one {
  top: 20%;
  right: 8%;
  width: 340px;
  height: 340px;
  background: rgba(102, 94, 255, 0.25);
}

.showcase-glow--two {
  bottom: -80px;
  left: -100px;
  width: 400px;
  height: 400px;
  background: rgba(24, 189, 170, 0.13);
}

.showcase-top {
  position: relative;
  z-index: 2;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.showcase-edition {
  padding: 6px 10px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 999px;
  color: rgba(211, 218, 250, 0.56);
  font-size: 9px;
  font-weight: 700;
  letter-spacing: 0.14em;
  white-space: nowrap;
}

.showcase-content {
  position: relative;
  z-index: 2;
  display: flex;
  flex: 1;
  flex-direction: column;
  justify-content: center;
  padding: clamp(28px, 4vh, 52px) 0 12px;
}

.showcase-copy {
  max-width: 590px;
}

.showcase-eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 9px;
  color: #9c98ff;
  font-size: 10.5px;
  font-weight: 800;
  letter-spacing: 0.17em;
}

.showcase-eyebrow i {
  width: 6px;
  height: 6px;
  border-radius: 2px;
  background: #52ddc0;
  box-shadow: 0 0 14px rgba(82, 221, 192, 0.8);
  transform: rotate(45deg);
}

.showcase-copy h1 {
  margin-top: 20px;
  color: #fff;
  font-size: clamp(42px, 4.4vw, 66px);
  font-weight: 760;
  letter-spacing: -0.055em;
  line-height: 1.13;
}

.showcase-copy h1 span {
  background: linear-gradient(100deg, #b7b3ff 0%, #7f7aff 42%, #58d8c7 105%);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}

.showcase-copy p {
  margin-top: 20px;
  color: rgba(210, 218, 248, 0.64);
  font-size: clamp(13px, 1.15vw, 15px);
  line-height: 1.9;
}

.showcase-visual {
  position: relative;
  width: min(100%, 540px);
  height: 228px;
  margin-top: clamp(10px, 2.5vh, 28px);
}

.visual-core {
  position: absolute;
  z-index: 2;
  top: 42%;
  left: 52%;
  display: flex;
  width: 96px;
  height: 96px;
  align-items: center;
  justify-content: center;
  border: 1px solid rgba(255, 255, 255, 0.22);
  border-radius: 31px;
  background:
    radial-gradient(circle at 28% 18%, rgba(255, 255, 255, 0.45), transparent 36%),
    linear-gradient(140deg, #7772ff, #5551e4 46%, #2fc1b4 118%);
  box-shadow:
    0 30px 70px -16px rgba(73, 72, 234, 0.72),
    inset 0 1px 0 rgba(255, 255, 255, 0.4);
  transform: translate(-50%, -50%) rotate(-8deg);
  animation: core-float 6s ease-in-out infinite;
}

.visual-core::before {
  position: absolute;
  inset: -18px;
  border: 1px solid rgba(159, 152, 255, 0.24);
  border-radius: 40px;
  content: '';
  animation: core-pulse 3.8s ease-out infinite;
}

.visual-core-inner {
  display: flex;
  width: 66px;
  height: 66px;
  align-items: center;
  justify-content: center;
  border: 1px solid rgba(255, 255, 255, 0.2);
  border-radius: 24px;
  background: rgba(11, 15, 48, 0.2);
  transform: rotate(8deg);
}

.visual-core-inner svg {
  width: 31px;
  height: 31px;
  color: #fff;
}

.visual-orbit {
  position: absolute;
  top: 42%;
  left: 52%;
  border: 1px solid rgba(170, 168, 255, 0.14);
  border-radius: 50%;
  transform: translate(-50%, -50%);
}

.visual-orbit--outer {
  width: 470px;
  height: 230px;
  border-style: dashed;
  transform: translate(-50%, -50%) rotate(-11deg);
}

.visual-orbit--middle {
  width: 334px;
  height: 164px;
  border-color: rgba(113, 220, 207, 0.17);
  transform: translate(-50%, -50%) rotate(12deg);
}

.visual-orbit--inner {
  width: 192px;
  height: 192px;
  border-color: rgba(168, 160, 255, 0.17);
}

.orbit-dot {
  position: absolute;
  z-index: 3;
  width: 8px;
  height: 8px;
  border: 2px solid #141c43;
  border-radius: 50%;
  background: #69e0cc;
  box-shadow: 0 0 18px rgba(105, 224, 204, 0.9);
}

.orbit-dot--one {
  top: 21%;
  left: 71%;
}

.orbit-dot--two {
  top: 79%;
  left: 30%;
  background: #aaa6ff;
  box-shadow: 0 0 18px rgba(170, 166, 255, 0.9);
}

.visual-axis {
  position: absolute;
  top: 42%;
  left: 52%;
  background: linear-gradient(90deg, transparent, rgba(255, 255, 255, 0.13), transparent);
  transform: translate(-50%, -50%);
}

.visual-axis--x {
  width: 520px;
  height: 1px;
}

.visual-axis--y {
  width: 1px;
  height: 236px;
  background: linear-gradient(180deg, transparent, rgba(255, 255, 255, 0.11), transparent);
}

.float-card {
  position: absolute;
  z-index: 4;
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 10px 11px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  border-radius: 15px;
  background: rgba(19, 27, 65, 0.68);
  box-shadow:
    0 22px 44px -20px rgba(0, 0, 0, 0.62),
    inset 0 1px 0 rgba(255, 255, 255, 0.09);
  backdrop-filter: blur(18px);
  animation: card-float 7s ease-in-out infinite;
}

.float-card small {
  display: block;
  color: rgba(191, 200, 238, 0.55);
  font-size: 8.5px;
  line-height: 1.4;
}

.float-card strong {
  display: block;
  margin-top: 1px;
  color: #fff;
  font-size: 10.5px;
  font-weight: 650;
  white-space: nowrap;
}

.float-icon {
  display: inline-flex;
  width: 29px;
  height: 29px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 9px;
}

.float-icon svg {
  width: 14px;
  height: 14px;
}

.float-icon--mint {
  background: rgba(64, 218, 190, 0.15);
  color: #62e1c8;
}

.float-icon--violet {
  background: rgba(129, 120, 255, 0.18);
  color: #b1adff;
}

.float-icon--success {
  background: rgba(89, 223, 178, 0.13);
  color: #69e0c3;
}

.float-card--knowledge {
  top: 1px;
  left: 0;
  animation-delay: -1.6s;
}

.float-tag {
  margin-left: 5px;
  padding: 2px 5px;
  border-radius: 5px;
  background: rgba(98, 225, 200, 0.12);
  color: #6de1ca;
  font-size: 7.5px;
  font-weight: 800;
  letter-spacing: 0.05em;
}

.float-card--answer {
  right: 0;
  bottom: 0;
  display: block;
  width: 188px;
  padding: 11px 12px;
  animation-delay: -3.8s;
}

.float-answer-head {
  display: flex;
  align-items: center;
  gap: 8px;
}

.typing-lines {
  display: flex;
  flex-direction: column;
  gap: 5px;
  margin-top: 10px;
  padding-left: 38px;
}

.typing-lines span {
  height: 4px;
  border-radius: 99px;
  background: linear-gradient(90deg, rgba(160, 156, 255, 0.46), rgba(87, 213, 195, 0.18));
}

.typing-lines span:nth-child(2) {
  opacity: 0.7;
}

.typing-lines span:nth-child(3) {
  opacity: 0.42;
}

.float-card--ticket {
  bottom: 10px;
  left: 14px;
  animation-delay: -5.2s;
}

@keyframes core-float {
  50% {
    transform: translate(-50%, calc(-50% - 9px)) rotate(-4deg);
  }
}

@keyframes core-pulse {
  0% {
    opacity: 0.6;
    transform: scale(0.88);
  }
  75%,
  100% {
    opacity: 0;
    transform: scale(1.34);
  }
}

@keyframes card-float {
  50% {
    transform: translateY(-7px);
  }
}

.showcase-metrics {
  position: relative;
  z-index: 2;
  display: flex;
  align-items: stretch;
  gap: clamp(16px, 2.2vw, 28px);
  padding-top: 22px;
  border-top: 1px solid rgba(255, 255, 255, 0.085);
}

.metric-item {
  flex: 1;
}

.metric-item strong {
  display: block;
  color: #fff;
  font-size: clamp(22px, 2.1vw, 28px);
  font-weight: 760;
  letter-spacing: -0.04em;
  line-height: 1.1;
}

.metric-item strong span {
  margin-left: 2px;
  color: rgba(188, 196, 235, 0.6);
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0;
}

.metric-item p {
  margin-top: 6px;
  color: rgba(192, 201, 236, 0.45);
  font-size: 10px;
  line-height: 1.65;
}

.metric-divider {
  width: 1px;
  background: rgba(255, 255, 255, 0.085);
}

.showcase-footer {
  position: relative;
  z-index: 2;
  display: flex;
  justify-content: space-between;
  gap: 16px;
  margin-top: 24px;
  color: rgba(190, 198, 232, 0.35);
  font-size: 9px;
  letter-spacing: 0.04em;
}

.login-panel {
  position: relative;
  display: flex;
  min-height: 100dvh;
  flex-direction: column;
  justify-content: center;
  overflow: hidden;
  padding: 40px clamp(30px, 5.5vw, 84px) 26px;
  background:
    radial-gradient(700px 420px at 100% 0%, rgba(112, 104, 246, 0.09), transparent 66%),
    radial-gradient(500px 360px at 0% 100%, rgba(22, 190, 170, 0.055), transparent 66%),
    #f7f8fc;
}

.login-panel-glow {
  position: absolute;
  top: -120px;
  right: -100px;
  width: 310px;
  height: 310px;
  border: 1px solid rgba(88, 86, 232, 0.075);
  border-radius: 50%;
  box-shadow:
    0 0 0 50px rgba(88, 86, 232, 0.022),
    0 0 0 102px rgba(88, 86, 232, 0.015);
  pointer-events: none;
}

.login-form-wrap {
  position: relative;
  z-index: 1;
  width: 100%;
  max-width: 404px;
  margin: auto;
}

.mobile-brand {
  display: none;
  margin-bottom: 42px;
}

.login-welcome .eyebrow {
  color: var(--primary);
}

.login-welcome h2 {
  margin-top: 14px;
  color: var(--ink);
  font-size: clamp(29px, 2.6vw, 37px);
  font-weight: 780;
  letter-spacing: -0.045em;
  line-height: 1.22;
}

.login-welcome p {
  margin-top: 12px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.75;
}

.login-alert {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  margin-top: 22px;
  padding: 11px 13px;
  border: 1px solid rgba(233, 71, 101, 0.16);
  border-radius: 12px;
  background: rgba(255, 233, 238, 0.75);
  color: #c6304e;
  font-size: 12px;
  font-weight: 600;
  line-height: 1.6;
}

.login-alert svg {
  width: 16px;
  height: 16px;
  flex: 0 0 auto;
  margin-top: 2px;
}

.alert-enter-active,
.alert-leave-active {
  transition:
    opacity 0.22s ease,
    transform 0.3s var(--ease);
}

.alert-enter-from,
.alert-leave-to {
  opacity: 0;
  transform: translateY(-5px);
}

.login-form {
  display: flex;
  flex-direction: column;
  gap: 19px;
  margin-top: 30px;
}

.login-form .field {
  gap: 8px;
}

.login-form .field-label {
  color: var(--ink-2);
  font-size: 12px;
  font-weight: 700;
}

.login-input {
  position: relative;
  display: flex;
  align-items: center;
}

.login-input > svg {
  position: absolute;
  left: 15px;
  width: 17px;
  height: 17px;
  color: #959db5;
  pointer-events: none;
  transition: color 0.2s ease;
}

.login-input input {
  width: 100%;
  height: 50px;
  padding: 0 46px 0 43px;
  border: 1px solid rgba(18, 29, 71, 0.13);
  border-radius: 14px;
  background: rgba(255, 255, 255, 0.78);
  box-shadow:
    inset 0 1px 2px rgba(17, 26, 63, 0.025),
    0 2px 6px rgba(17, 26, 63, 0.025);
  color: var(--ink);
  font-size: 14px;
  outline: none;
  transition:
    border-color 0.2s ease,
    box-shadow 0.2s ease,
    background 0.2s ease;
}

.login-input input::placeholder {
  color: #a3aabd;
}

.login-input input:hover {
  border-color: rgba(88, 86, 232, 0.3);
}

.login-input:focus-within input {
  border-color: rgba(88, 86, 232, 0.72);
  background: #fff;
  box-shadow:
    0 0 0 4px rgba(88, 86, 232, 0.095),
    0 8px 20px -14px rgba(88, 86, 232, 0.35);
}

.login-input:focus-within > svg {
  color: var(--primary);
}

.password-toggle {
  position: absolute;
  right: 7px;
  display: inline-flex;
  width: 36px;
  height: 36px;
  align-items: center;
  justify-content: center;
  border-radius: 10px;
  background: transparent;
  color: #8e96ad;
  transition:
    background 0.18s ease,
    color 0.18s ease;
}

.password-toggle:hover {
  background: rgba(88, 86, 232, 0.07);
  color: var(--primary);
}

.password-toggle svg {
  width: 17px;
  height: 17px;
}

.login-between {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: -4px;
  color: var(--muted-2);
  font-size: 10.5px;
}

.login-between span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.login-between svg {
  width: 12px;
  height: 12px;
}

.login-submit {
  display: inline-flex;
  width: 100%;
  height: 52px;
  align-items: center;
  justify-content: center;
  gap: 9px;
  margin-top: 2px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  border-radius: 14px;
  background:
    linear-gradient(135deg, rgba(255, 255, 255, 0.16), transparent 42%),
    linear-gradient(135deg, #6662f2 0%, #5551e4 56%, #4844d2 100%);
  box-shadow:
    0 18px 34px -14px rgba(78, 75, 220, 0.64),
    inset 0 1px 0 rgba(255, 255, 255, 0.22);
  color: #fff;
  font-size: 14px;
  font-weight: 700;
  transition:
    transform 0.2s var(--ease),
    box-shadow 0.2s ease,
    filter 0.2s ease;
}

.login-submit:hover:not(:disabled) {
  box-shadow:
    0 22px 40px -14px rgba(78, 75, 220, 0.7),
    inset 0 1px 0 rgba(255, 255, 255, 0.25);
  filter: brightness(1.04);
  transform: translateY(-1px);
}

.login-submit:active:not(:disabled) {
  transform: translateY(0) scale(0.99);
}

.login-submit:disabled {
  cursor: wait;
  opacity: 0.7;
}

.login-submit svg {
  width: 17px;
  height: 17px;
}

.login-submit .spin {
  animation: spin 0.9s linear infinite;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

.demo-box {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 22px;
  padding: 10px 11px;
  border: 1px dashed rgba(88, 86, 232, 0.2);
  border-radius: 13px;
  background: rgba(238, 237, 255, 0.5);
}

.demo-icon {
  display: inline-flex;
  width: 28px;
  height: 28px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 9px;
  background: rgba(255, 255, 255, 0.8);
  color: var(--primary);
}

.demo-icon svg {
  width: 14px;
  height: 14px;
}

.demo-copy {
  min-width: 0;
  flex: 1;
}

.demo-copy small {
  display: block;
  color: var(--muted);
  font-size: 9px;
  line-height: 1.4;
}

.demo-copy p {
  display: flex;
  align-items: center;
  gap: 5px;
  margin-top: 1px;
  color: var(--muted);
  font-size: 10px;
}

.demo-copy code {
  padding: 1px 5px;
  border-radius: 5px;
  background: rgba(255, 255, 255, 0.85);
  color: var(--ink-2);
  font-family: var(--font-mono);
  font-size: 9.5px;
  font-weight: 600;
}

.demo-fill {
  flex: 0 0 auto;
  padding: 6px 9px;
  border-radius: 8px;
  background: #fff;
  box-shadow: var(--shadow-xs);
  color: var(--primary-strong);
  font-size: 10px;
  font-weight: 700;
  transition:
    background 0.18s ease,
    transform 0.18s var(--ease);
}

.demo-fill:hover {
  background: var(--primary);
  color: #fff;
  transform: translateY(-1px);
}

.login-assurance {
  display: flex;
  align-items: center;
  justify-content: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 27px;
  color: var(--muted-2);
  font-size: 9.5px;
}

.login-assurance span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  white-space: nowrap;
}

.login-assurance svg {
  width: 12px;
  height: 12px;
  color: var(--teal);
}

.login-assurance i {
  width: 2px;
  height: 2px;
  border-radius: 50%;
  background: #b8bfd1;
}

.login-panel-footer {
  position: relative;
  z-index: 1;
  margin-top: 28px;
  color: var(--muted-2);
  font-size: 10px;
  text-align: center;
}

@media (max-width: 1080px) {
  .login-page {
    grid-template-columns: minmax(0, 1fr) minmax(400px, 0.95fr);
  }

  .showcase-visual {
    transform: scale(0.9);
    transform-origin: 35% 50%;
  }

  .showcase-copy h1 {
    font-size: clamp(38px, 4.2vw, 50px);
  }
}

@media (max-width: 900px) {
  .login-page {
    display: block;
  }

  .login-showcase {
    display: none;
  }

  .login-panel {
    min-height: 100dvh;
    padding: 34px 24px 24px;
  }

  .mobile-brand {
    display: block;
  }

  .login-panel-glow {
    top: -150px;
    right: -110px;
  }
}

@media (max-width: 480px) {
  .login-panel {
    padding: 26px 20px 22px;
  }

  .mobile-brand {
    margin-bottom: 34px;
  }

  .login-welcome h2 {
    font-size: 29px;
  }

  .login-form {
    margin-top: 25px;
  }
}
</style>

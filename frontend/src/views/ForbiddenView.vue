<script setup lang="ts">
import { useRouter } from 'vue-router'
import { ArrowLeft, ArrowRight, House, ShieldOff } from 'lucide-vue-next'

import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const auth = useAuthStore()

function goBack(): void {
  if (window.history.length > 1) router.back()
  else router.push('/dashboard')
}
</script>

<template>
  <div class="forbidden-page">
    <div class="forbidden-orb" aria-hidden="true">
      <span class="orbit orbit--one" />
      <span class="orbit orbit--two" />
      <span class="core"><ShieldOff /></span>
    </div>
    <span class="eyebrow">403 · ACCESS RESTRICTED</span>
    <h1>这个页面暂时不对你开放</h1>
    <p>
      当前账号「{{ auth.displayName }}」没有访问该页面所需的权限。
      如果你认为这是一次误判，请联系系统管理员调整角色。
    </p>
    <div class="forbidden-actions">
      <button type="button" class="btn btn-outline" @click="goBack">
        <ArrowLeft />
        返回上一页
      </button>
      <button type="button" class="btn btn-primary" @click="router.push('/dashboard')">
        <House />
        回到工作台
        <ArrowRight />
      </button>
    </div>
    <div class="forbidden-note">
      <span><ShieldOff /> 已按最小权限原则限制访问</span>
      <span>当前角色：{{ auth.roleLabel }}</span>
    </div>
  </div>
</template>

<style scoped>
.forbidden-page {
  display: flex;
  min-height: min(680px, calc(100dvh - var(--topbar-h) - 84px));
  align-items: center;
  justify-content: center;
  flex-direction: column;
  padding: 30px 16px;
  text-align: center;
}

.forbidden-orb {
  position: relative;
  display: flex;
  width: 158px;
  height: 158px;
  align-items: center;
  justify-content: center;
  margin-bottom: 27px;
}

.orbit {
  position: absolute;
  border-radius: 50%;
}

.orbit--one {
  inset: 0;
  border: 1px dashed rgba(88, 86, 232, 0.24);
  animation: slow-spin 28s linear infinite;
}

.orbit--two {
  inset: 22px;
  border: 1px solid rgba(15, 180, 147, 0.2);
}

.core {
  position: relative;
  z-index: 1;
  display: inline-flex;
  width: 82px;
  height: 82px;
  align-items: center;
  justify-content: center;
  border: 1px solid rgba(255, 255, 255, 0.65);
  border-radius: 27px;
  background:
    radial-gradient(circle at 25% 18%, rgba(255, 255, 255, 0.44), transparent 40%),
    linear-gradient(140deg, #7772fb, #5854e7 55%, #30bfb2 118%);
  box-shadow:
    0 28px 50px -22px rgba(80, 78, 225, 0.66),
    inset 0 1px 0 rgba(255, 255, 255, 0.35);
  color: #fff;
  transform: rotate(-5deg);
}

.core svg {
  width: 34px;
  height: 34px;
  transform: rotate(5deg);
}

.forbidden-page .eyebrow {
  color: var(--primary);
}

.forbidden-page h1 {
  margin-top: 16px;
  color: var(--ink);
  font-size: clamp(25px, 3.2vw, 36px);
  font-weight: 780;
  letter-spacing: -0.045em;
  line-height: 1.25;
}

.forbidden-page > p {
  max-width: 470px;
  margin-top: 12px;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.85;
}

.forbidden-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 10px;
  margin-top: 26px;
}

.forbidden-note {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 8px 18px;
  margin-top: 34px;
  color: var(--muted-2);
  font-size: 10px;
}

.forbidden-note span {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.forbidden-note svg {
  width: 12px;
  height: 12px;
  color: var(--primary);
}
</style>

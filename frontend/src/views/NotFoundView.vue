<script setup lang="ts">
import { useRouter } from 'vue-router'
import { ArrowLeft, ArrowRight, Compass, Orbit } from 'lucide-vue-next'

import BrandMark from '@/components/BrandMark.vue'

const router = useRouter()

function goBack(): void {
  if (window.history.length > 1) router.back()
  else router.push('/dashboard')
}
</script>

<template>
  <div class="not-found-page">
    <div class="nf-grid" aria-hidden="true" />
    <div class="nf-glow nf-glow--one" aria-hidden="true" />
    <div class="nf-glow nf-glow--two" aria-hidden="true" />

    <header class="nf-header">
      <BrandMark tone="light" subtitle="INTELLIGENT IT OPERATIONS" />
      <button type="button" class="nf-home" @click="router.push('/dashboard')">
        返回工作台
        <ArrowRight />
      </button>
    </header>

    <main class="nf-main">
      <div class="nf-visual" aria-hidden="true">
        <span class="nf-orbit nf-orbit--outer" />
        <span class="nf-orbit nf-orbit--inner" />
        <span class="nf-dot nf-dot--one" />
        <span class="nf-dot nf-dot--two" />
        <strong class="nf-code">404</strong>
        <span class="nf-core"><Compass /></span>
      </div>
      <span class="nf-eyebrow">LOST IN THE ORBIT</span>
      <h1>这片区域还没有被探索</h1>
      <p>
        你访问的页面可能已经移动、被删除，或者从未存在。
        别担心，回到工作台，我们还有很多问题可以一起解决。
      </p>
      <div class="nf-actions">
        <button type="button" class="nf-btn nf-btn--ghost" @click="goBack">
          <ArrowLeft />
          返回上一页
        </button>
        <button type="button" class="nf-btn nf-btn--white" @click="router.push('/dashboard')">
          回到工作台
          <ArrowRight />
        </button>
      </div>
    </main>

    <footer class="nf-footer">
      <span>© 2026 Aurora Ops</span>
      <span class="nf-footer-mid"><Orbit /> 智能运维工作台</span>
      <span>ERROR · 404</span>
    </footer>
  </div>
</template>

<style scoped>
.not-found-page {
  position: relative;
  display: flex;
  min-height: 100dvh;
  flex-direction: column;
  overflow: hidden;
  padding: 28px clamp(24px, 4vw, 56px) 26px;
  background:
    radial-gradient(900px 600px at 76% 10%, rgba(83, 78, 222, 0.34), transparent 60%),
    radial-gradient(700px 500px at 6% 96%, rgba(22, 190, 170, 0.16), transparent 64%),
    linear-gradient(150deg, #0a1029 0%, #0d1434 48%, #101739 100%);
  color: #fff;
}

.nf-grid {
  position: absolute;
  inset: 0;
  opacity: 0.65;
  background-image:
    linear-gradient(rgba(255, 255, 255, 0.035) 1px, transparent 1px),
    linear-gradient(90deg, rgba(255, 255, 255, 0.035) 1px, transparent 1px);
  background-size: 56px 56px;
  mask-image: radial-gradient(circle at 55% 45%, #000 0%, transparent 76%);
  pointer-events: none;
}

.nf-glow {
  position: absolute;
  border-radius: 50%;
  filter: blur(95px);
  pointer-events: none;
}

.nf-glow--one {
  top: 8%;
  right: 14%;
  width: 340px;
  height: 340px;
  background: rgba(101, 94, 255, 0.26);
}

.nf-glow--two {
  bottom: -120px;
  left: -80px;
  width: 360px;
  height: 360px;
  background: rgba(25, 190, 172, 0.14);
}

.nf-header {
  position: relative;
  z-index: 2;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.nf-home {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 12px;
  border: 1px solid rgba(255, 255, 255, 0.13);
  border-radius: 11px;
  background: rgba(255, 255, 255, 0.055);
  color: rgba(236, 240, 255, 0.8);
  font-size: 11px;
  font-weight: 650;
  transition:
    background 0.2s ease,
    border-color 0.2s ease;
}

.nf-home:hover {
  border-color: rgba(255, 255, 255, 0.24);
  background: rgba(255, 255, 255, 0.1);
  color: #fff;
}

.nf-home svg {
  width: 13px;
  height: 13px;
}

.nf-main {
  position: relative;
  z-index: 2;
  display: flex;
  width: 100%;
  max-width: 700px;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  margin: auto;
  padding: 24px 0;
  text-align: center;
}

.nf-visual {
  position: relative;
  display: flex;
  width: 260px;
  height: 170px;
  align-items: center;
  justify-content: center;
  margin-bottom: 14px;
}

.nf-orbit {
  position: absolute;
  border-radius: 50%;
  transform: translate(-50%, -50%);
}

.nf-orbit--outer {
  top: 50%;
  left: 50%;
  width: 100%;
  height: 76%;
  border: 1px solid rgba(175, 169, 255, 0.18);
  transform: translate(-50%, -50%) rotate(-10deg);
}

.nf-orbit--inner {
  top: 50%;
  left: 50%;
  width: 68%;
  height: 82%;
  border: 1px dashed rgba(112, 226, 208, 0.22);
  transform: translate(-50%, -50%) rotate(14deg);
}

.nf-dot {
  position: absolute;
  z-index: 2;
  width: 8px;
  height: 8px;
  border: 2px solid #101739;
  border-radius: 50%;
  background: #65e0c6;
  box-shadow: 0 0 16px rgba(101, 224, 198, 0.8);
}

.nf-dot--one {
  top: 14%;
  right: 13%;
}

.nf-dot--two {
  bottom: 17%;
  left: 12%;
  background: #a29dff;
  box-shadow: 0 0 16px rgba(162, 157, 255, 0.85);
}

.nf-code {
  position: relative;
  z-index: 1;
  color: rgba(240, 239, 255, 0.96);
  font-family: var(--font-display);
  font-size: 102px;
  font-weight: 760;
  letter-spacing: -0.075em;
  line-height: 1;
  text-shadow: 0 26px 60px rgba(71, 65, 210, 0.55);
}

.nf-core {
  position: absolute;
  z-index: 2;
  top: 4%;
  right: 21%;
  display: inline-flex;
  width: 47px;
  height: 47px;
  align-items: center;
  justify-content: center;
  border: 1px solid rgba(255, 255, 255, 0.25);
  border-radius: 15px;
  background:
    radial-gradient(circle at 25% 18%, rgba(255, 255, 255, 0.44), transparent 40%),
    linear-gradient(140deg, #7772fb, #5652e5 52%, #2bbdae);
  box-shadow: 0 18px 34px -14px rgba(76, 74, 224, 0.72);
  color: #fff;
  transform: rotate(9deg);
}

.nf-core svg {
  width: 21px;
  height: 21px;
  transform: rotate(-9deg);
}

.nf-eyebrow {
  color: #a5a1ff;
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 0.2em;
}

.nf-main h1 {
  margin-top: 14px;
  color: #fff;
  font-size: clamp(29px, 3.6vw, 42px);
  font-weight: 760;
  letter-spacing: -0.045em;
  line-height: 1.22;
}

.nf-main p {
  max-width: 470px;
  margin-top: 13px;
  color: rgba(210, 218, 248, 0.64);
  font-size: 13px;
  line-height: 1.85;
}

.nf-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 10px;
  margin-top: 25px;
}

.nf-btn {
  display: inline-flex;
  height: 45px;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 0 19px;
  border: 1px solid transparent;
  border-radius: 13px;
  font-size: 12.5px;
  font-weight: 700;
  transition:
    transform 0.2s var(--ease),
    background 0.2s ease,
    box-shadow 0.2s ease;
}

.nf-btn:hover {
  transform: translateY(-1px);
}

.nf-btn svg {
  width: 15px;
  height: 15px;
}

.nf-btn--white {
  background: #fff;
  box-shadow: 0 20px 38px -18px rgba(0, 0, 0, 0.55);
  color: #202655;
}

.nf-btn--white:hover {
  box-shadow: 0 24px 42px -18px rgba(0, 0, 0, 0.6);
}

.nf-btn--ghost {
  border-color: rgba(255, 255, 255, 0.17);
  background: rgba(255, 255, 255, 0.065);
  color: #fff;
}

.nf-btn--ghost:hover {
  background: rgba(255, 255, 255, 0.12);
}

.nf-footer {
  position: relative;
  z-index: 2;
  display: flex;
  justify-content: space-between;
  gap: 14px;
  color: rgba(188, 197, 234, 0.35);
  font-size: 9px;
  letter-spacing: 0.05em;
}

.nf-footer-mid {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.nf-footer-mid svg {
  width: 12px;
  height: 12px;
}

@media (max-width: 600px) {
  .not-found-page {
    padding: 22px 18px 20px;
  }

  .nf-visual {
    width: 220px;
    height: 150px;
  }

  .nf-code {
    font-size: 84px;
  }

  .nf-footer {
    justify-content: center;
  }

  .nf-footer > span:not(.nf-footer-mid) {
    display: none;
  }
}
</style>

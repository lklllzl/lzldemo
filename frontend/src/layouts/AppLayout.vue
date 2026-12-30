<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter, RouterLink, RouterView } from 'vue-router'
import {
  ArrowRight,
  BookOpenText,
  ChevronDown,
  ChevronRight,
  CircleUserRound,
  Command,
  LayoutDashboard,
  LogOut,
  Menu,
  PanelLeftClose,
  Search,
  ShieldCheck,
  Sparkles,
  Ticket,
  UsersRound,
} from 'lucide-vue-next'

import BrandMark from '@/components/BrandMark.vue'
import CommandPalette from '@/components/CommandPalette.vue'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const collapsed = ref(window.localStorage.getItem('aurora_ops_sidebar') === '1')
const mobileOpen = ref(false)
const paletteOpen = ref(false)
const profileOpen = ref(false)

const primaryNav = [
  { to: '/dashboard', label: '工作台', icon: LayoutDashboard },
  { to: '/tickets', label: '工单中心', icon: Ticket, permission: 'ticket:read' },
  { to: '/knowledge', label: '知识库', icon: BookOpenText, permission: 'knowledge:read' },
  { to: '/assistant', label: 'AI 助手', icon: Sparkles, permission: 'chat:use' },
]

const navItems = computed(() => primaryNav.filter((item) => !item.permission || auth.hasPerm(item.permission)))

function toggleCollapsed(): void {
  collapsed.value = !collapsed.value
  window.localStorage.setItem('aurora_ops_sidebar', collapsed.value ? '1' : '0')
}

function openMobile(): void {
  collapsed.value = false
  mobileOpen.value = true
}

watch(
  () => route.fullPath,
  () => {
    mobileOpen.value = false
    profileOpen.value = false
  },
)

function onKeydown(event: KeyboardEvent): void {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
    event.preventDefault()
    paletteOpen.value = !paletteOpen.value
  }
}

function onDocumentClick(event: MouseEvent): void {
  const target = event.target as HTMLElement | null
  if (!target?.closest('.profile-wrap')) profileOpen.value = false
}

async function logout(): Promise<void> {
  await auth.logout()
  await router.push('/login')
}

onMounted(() => {
  window.addEventListener('keydown', onKeydown)
  document.addEventListener('click', onDocumentClick)
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
  document.removeEventListener('click', onDocumentClick)
})
</script>

<template>
  <div
    class="app-shell"
    :class="{
      'sidebar-collapsed': collapsed,
      'mobile-open': mobileOpen,
    }"
  >
    <aside class="sidebar" aria-label="主导航">
      <div class="sidebar-glow" aria-hidden="true" />
      <div class="sidebar-brand">
        <BrandMark tone="light" :compact="collapsed" />
        <button
          v-if="mobileOpen"
          type="button"
          class="icon-btn mobile-close"
          aria-label="关闭菜单"
          @click="mobileOpen = false"
        >
          <PanelLeftClose />
        </button>
      </div>

      <div v-if="!collapsed" class="workspace-card">
        <span class="workspace-icon"><ShieldCheck /></span>
        <div class="workspace-copy">
          <small>当前工作空间</small>
          <strong>运维生产环境</strong>
        </div>
        <span class="workspace-online"><i /> 在线</span>
      </div>

      <nav class="sidebar-nav">
        <p v-if="!collapsed" class="nav-section-label">工作空间</p>
        <RouterLink
          v-for="item in navItems"
          :key="item.to"
          :to="item.to"
          class="nav-item"
          :title="collapsed ? item.label : undefined"
        >
          <span class="nav-icon"><component :is="item.icon" /></span>
          <span v-if="!collapsed" class="nav-text">{{ item.label }}</span>
          <span v-if="!collapsed && item.to === '/assistant'" class="nav-badge">AI</span>
        </RouterLink>

        <template v-if="auth.hasPerm('user:manage')">
          <p v-if="!collapsed" class="nav-section-label nav-section-label--manage">管理</p>
          <div v-else class="nav-divider" />
          <RouterLink
            to="/users"
            class="nav-item"
            :title="collapsed ? '用户管理' : undefined"
          >
            <span class="nav-icon"><UsersRound /></span>
            <span v-if="!collapsed" class="nav-text">用户管理</span>
          </RouterLink>
        </template>
      </nav>

      <div class="sidebar-bottom">
        <div v-if="!collapsed" class="sidebar-ai-card">
          <div class="ai-card-orb" aria-hidden="true">
            <span class="orb-core"><Sparkles /></span>
            <i class="orb-ring" />
          </div>
          <strong>让 AI 接手重复排查</strong>
          <p>从知识库与历史工单中，快速找到可执行答案。</p>
          <RouterLink to="/assistant" class="ai-card-link">
            问问 Copilot
            <ArrowRight />
          </RouterLink>
        </div>

        <div v-if="!collapsed" class="sidebar-foot">
          <span class="avatar avatar--dark">{{ auth.initials }}</span>
          <div class="sidebar-foot-copy">
            <strong>{{ auth.displayName }}</strong>
            <small>{{ auth.roleLabel }}</small>
          </div>
          <span class="sidebar-foot-status" title="账号状态正常" />
        </div>
        <div v-else class="sidebar-foot sidebar-foot--mini" :title="auth.displayName">
          <span class="avatar avatar--dark">{{ auth.initials }}</span>
        </div>
      </div>
    </aside>

    <Transition name="scrim">
      <div v-if="mobileOpen" class="sidebar-scrim" @click="mobileOpen = false" />
    </Transition>

    <div class="main-area">
      <header class="topbar">
        <div class="topbar-left">
          <button
            type="button"
            class="icon-btn topbar-menu-mobile"
            aria-label="打开导航菜单"
            @click="openMobile"
          >
            <Menu />
          </button>
          <button
            type="button"
            class="icon-btn topbar-collapse"
            :aria-label="collapsed ? '展开侧边栏' : '收起侧边栏'"
            @click="toggleCollapsed"
          >
            <PanelLeftClose :class="{ flipped: collapsed }" />
          </button>
          <div class="crumbs" aria-label="面包屑">
            <span>Workspace</span>
            <ChevronRight />
            <strong>{{ route.meta.title || '工作台' }}</strong>
          </div>
        </div>

        <div class="topbar-right">
          <button type="button" class="search-trigger" aria-label="搜索页面或操作" @click="paletteOpen = true">
            <Search />
            <span class="search-trigger-text">搜索页面或操作…</span>
            <kbd><Command /> K</kbd>
          </button>

          <span class="service-chip">
            <i />
            服务在线
          </span>

          <div class="profile-wrap">
            <button
              type="button"
              class="profile-trigger"
              aria-haspopup="menu"
              :aria-expanded="profileOpen"
              @click.stop="profileOpen = !profileOpen"
            >
              <span class="avatar">{{ auth.initials }}</span>
              <span class="profile-trigger-copy">
                <strong>{{ auth.displayName }}</strong>
                <small>{{ auth.roleLabel }}</small>
              </span>
              <ChevronDown :class="{ rotated: profileOpen }" />
            </button>

            <Transition name="fade-slide">
              <div v-if="profileOpen" class="profile-menu" role="menu">
                <div class="profile-menu-head">
                  <span class="avatar avatar--large">{{ auth.initials }}</span>
                  <div>
                    <strong>{{ auth.displayName }}</strong>
                    <small>{{ auth.roleLabel }} · {{ auth.user?.permissions.length || 0 }} 项权限</small>
                  </div>
                </div>
                <div class="profile-menu-meta">
                  <span><CircleUserRound /> 账号状态</span>
                  <strong>正常</strong>
                </div>
                <button type="button" class="profile-menu-item danger" role="menuitem" @click="logout">
                  <LogOut />
                  退出登录
                </button>
              </div>
            </Transition>
          </div>
        </div>
      </header>

      <main class="main-content" :class="{ 'main-content--flush': route.meta.flush }">
        <RouterView v-slot="{ Component }">
          <Transition name="fade-slide" mode="out-in">
            <component :is="Component" :key="route.path" />
          </Transition>
        </RouterView>
      </main>
    </div>

    <CommandPalette v-model="paletteOpen" />
  </div>
</template>

<style scoped>
.app-shell {
  min-height: 100vh;
  --current-sidebar: var(--sidebar-w);
}

.app-shell.sidebar-collapsed {
  --current-sidebar: 86px;
}

.sidebar {
  position: fixed;
  z-index: 60;
  inset: 0 auto 0 0;
  display: flex;
  width: var(--current-sidebar);
  flex-direction: column;
  overflow: hidden;
  padding: 24px 16px 18px;
  border-right: 1px solid rgba(255, 255, 255, 0.055);
  background:
    radial-gradient(320px 240px at 0% 0%, rgba(107, 99, 255, 0.22), transparent 66%),
    radial-gradient(260px 300px at 100% 100%, rgba(26, 197, 178, 0.12), transparent 64%),
    linear-gradient(180deg, #0d1430 0%, #0b1129 58%, #0a0f25 100%);
  box-shadow: 22px 0 60px -40px rgba(4, 9, 31, 0.55);
  color: var(--sidebar-ink);
  transition:
    width 0.38s var(--ease),
    transform 0.38s var(--ease),
    padding 0.38s var(--ease);
}

.sidebar::after {
  position: absolute;
  right: -90px;
  bottom: 120px;
  width: 220px;
  height: 220px;
  border: 1px solid rgba(255, 255, 255, 0.055);
  border-radius: 50%;
  box-shadow:
    0 0 0 42px rgba(255, 255, 255, 0.018),
    0 0 0 86px rgba(255, 255, 255, 0.012);
  content: '';
  pointer-events: none;
}

.sidebar-glow {
  position: absolute;
  top: -80px;
  left: -60px;
  width: 220px;
  height: 220px;
  border-radius: 50%;
  background: rgba(108, 99, 255, 0.2);
  filter: blur(70px);
  pointer-events: none;
}

.sidebar-brand {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 2px 8px 0;
}

.sidebar-collapsed .sidebar-brand {
  justify-content: center;
  padding: 2px 0 0;
}

.workspace-card {
  position: relative;
  z-index: 1;
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 25px;
  padding: 11px 12px;
  border: 1px solid rgba(255, 255, 255, 0.075);
  border-radius: 15px;
  background: rgba(255, 255, 255, 0.045);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.04);
}

.workspace-icon {
  display: inline-flex;
  width: 34px;
  height: 34px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border-radius: 10px;
  background: rgba(113, 106, 255, 0.18);
  color: #b7b4ff;
}

.workspace-icon svg {
  width: 17px;
  height: 17px;
}

.workspace-copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  line-height: 1.35;
}

.workspace-copy small {
  color: rgba(206, 212, 245, 0.5);
  font-size: 9.5px;
  letter-spacing: 0.04em;
}

.workspace-copy strong {
  overflow: hidden;
  font-size: 12px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.workspace-online {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 4px;
  color: #62dfc4;
  font-size: 9.5px;
  font-weight: 650;
}

.workspace-online i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: #49dcbb;
  box-shadow: 0 0 0 3px rgba(73, 220, 187, 0.12);
}

.sidebar-nav {
  position: relative;
  z-index: 1;
  display: flex;
  min-height: 0;
  flex: 1;
  flex-direction: column;
  gap: 5px;
  margin-top: 26px;
  overflow-y: auto;
  overflow-x: hidden;
}

.nav-section-label {
  padding: 0 12px 6px;
  color: rgba(190, 198, 237, 0.42);
  font-size: 9.5px;
  font-weight: 750;
  letter-spacing: 0.16em;
  text-transform: uppercase;
}

.nav-section-label--manage {
  margin-top: 20px;
}

.nav-divider {
  width: 34px;
  height: 1px;
  margin: 12px auto 8px;
  background: rgba(255, 255, 255, 0.1);
}

.nav-item {
  position: relative;
  display: flex;
  min-height: 46px;
  align-items: center;
  gap: 11px;
  padding: 0 12px;
  border: 1px solid transparent;
  border-radius: 13px;
  color: #9ca5c8;
  font-size: 13.5px;
  font-weight: 600;
  transition:
    background 0.2s ease,
    color 0.2s ease,
    border-color 0.2s ease,
    transform 0.2s var(--ease);
}

.nav-item:hover {
  background: rgba(255, 255, 255, 0.05);
  color: #e9ecff;
}

.nav-item.router-link-active {
  border-color: rgba(255, 255, 255, 0.09);
  background:
    linear-gradient(100deg, rgba(112, 105, 255, 0.32), rgba(87, 84, 226, 0.12));
  box-shadow:
    0 12px 26px -16px rgba(80, 78, 225, 0.55),
    inset 0 1px 0 rgba(255, 255, 255, 0.1);
  color: #fff;
}

.nav-item.router-link-active::before {
  position: absolute;
  left: -16px;
  width: 3px;
  height: 22px;
  border-radius: 0 4px 4px 0;
  background: linear-gradient(180deg, #9f9cff, #46d7c4);
  box-shadow: 0 0 16px rgba(133, 125, 255, 0.8);
  content: '';
}

.nav-icon {
  display: inline-flex;
  width: 22px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
}

.nav-icon svg {
  width: 18px;
  height: 18px;
}

.nav-text {
  flex: 1;
  white-space: nowrap;
}

.nav-badge {
  padding: 2px 6px;
  border: 1px solid rgba(255, 255, 255, 0.12);
  border-radius: 6px;
  background: rgba(255, 255, 255, 0.08);
  color: #c7c4ff;
  font-size: 8.5px;
  font-weight: 800;
  letter-spacing: 0.06em;
}

.sidebar-collapsed .nav-item {
  justify-content: center;
  padding: 0;
}

.sidebar-collapsed .nav-item.router-link-active::before {
  left: -16px;
}

.sidebar-bottom {
  position: relative;
  z-index: 1;
  margin-top: auto;
  padding-top: 16px;
}

.sidebar-ai-card {
  position: relative;
  overflow: hidden;
  margin-bottom: 14px;
  padding: 17px 15px 15px;
  border: 1px solid rgba(255, 255, 255, 0.1);
  border-radius: 19px;
  background:
    radial-gradient(180px 130px at 90% 0%, rgba(84, 227, 205, 0.2), transparent 62%),
    linear-gradient(145deg, rgba(111, 103, 255, 0.3), rgba(64, 63, 178, 0.16));
  box-shadow:
    0 24px 40px -26px rgba(0, 0, 0, 0.6),
    inset 0 1px 0 rgba(255, 255, 255, 0.09);
}

.sidebar-ai-card::after {
  position: absolute;
  top: -34px;
  right: -30px;
  width: 94px;
  height: 94px;
  border: 1px solid rgba(255, 255, 255, 0.09);
  border-radius: 50%;
  content: '';
}

.ai-card-orb {
  position: relative;
  width: 35px;
  height: 35px;
  margin-bottom: 12px;
}

.orb-core {
  position: relative;
  z-index: 1;
  display: inline-flex;
  width: 35px;
  height: 35px;
  align-items: center;
  justify-content: center;
  border: 1px solid rgba(255, 255, 255, 0.25);
  border-radius: 12px;
  background: linear-gradient(145deg, #7e7aff, #44c8bb);
  box-shadow: 0 10px 22px -8px rgba(81, 89, 244, 0.8);
  color: #fff;
}

.orb-core svg {
  width: 17px;
  height: 17px;
}

.orb-ring {
  position: absolute;
  inset: -7px;
  border: 1px dashed rgba(180, 239, 231, 0.35);
  border-radius: 16px;
  animation: slow-spin 18s linear infinite;
}

.sidebar-ai-card strong {
  display: block;
  color: #fff;
  font-size: 12.5px;
  font-weight: 700;
  letter-spacing: -0.01em;
}

.sidebar-ai-card p {
  margin: 5px 0 12px;
  color: rgba(213, 219, 251, 0.66);
  font-size: 10.5px;
  line-height: 1.6;
}

.ai-card-link {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  color: #fff;
  font-size: 11px;
  font-weight: 700;
  transition: gap 0.2s var(--ease);
}

.ai-card-link:hover {
  gap: 8px;
}

.ai-card-link svg {
  width: 13px;
  height: 13px;
}

.sidebar-foot {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 11px 9px 3px;
  border-top: 1px solid rgba(255, 255, 255, 0.075);
}

.sidebar-foot-copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  line-height: 1.35;
}

.sidebar-foot-copy strong {
  overflow: hidden;
  color: #fff;
  font-size: 12px;
  font-weight: 650;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.sidebar-foot-copy small {
  color: rgba(198, 204, 233, 0.5);
  font-size: 9.5px;
}

.sidebar-foot-status {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #55dfc3;
  box-shadow: 0 0 0 4px rgba(85, 223, 195, 0.12);
}

.sidebar-foot--mini {
  justify-content: center;
  padding: 14px 0 4px;
}

.avatar {
  display: inline-flex;
  width: 36px;
  height: 36px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border: 1px solid rgba(255, 255, 255, 0.2);
  border-radius: 12px;
  background:
    radial-gradient(circle at 25% 20%, rgba(255, 255, 255, 0.4), transparent 40%),
    linear-gradient(140deg, #6e69f6, #4c49d5);
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.25);
  color: #fff;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: 0.02em;
}

.avatar--dark {
  border-color: rgba(255, 255, 255, 0.13);
  background:
    radial-gradient(circle at 25% 20%, rgba(255, 255, 255, 0.28), transparent 40%),
    linear-gradient(140deg, #6761ec, #35a8ae);
}

.avatar--large {
  width: 42px;
  height: 42px;
  border-radius: 14px;
  font-size: 13px;
}

.main-area {
  display: flex;
  min-height: 100vh;
  flex-direction: column;
  margin-left: var(--current-sidebar);
  transition: margin-left 0.38s var(--ease);
}

.topbar {
  position: sticky;
  z-index: 40;
  top: 0;
  display: flex;
  height: var(--topbar-h);
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  padding: 0 clamp(18px, 3vw, 40px);
  border-bottom: 1px solid rgba(18, 29, 71, 0.055);
  background: rgba(243, 245, 251, 0.8);
  backdrop-filter: blur(18px) saturate(1.2);
}

.topbar-left,
.topbar-right {
  display: flex;
  align-items: center;
}

.topbar-left {
  min-width: 0;
  gap: 8px;
}

.topbar-right {
  gap: 12px;
}

.topbar-collapse {
  color: var(--muted);
}

.topbar-collapse svg {
  transition: transform 0.32s var(--ease);
}

.topbar-collapse svg.flipped {
  transform: rotate(180deg);
}

.topbar-menu-mobile {
  display: none;
}

.crumbs {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-left: 10px;
  color: var(--muted-2);
  font-size: 12px;
  white-space: nowrap;
}

.crumbs svg {
  width: 13px;
  height: 13px;
}

.crumbs strong {
  color: var(--ink-2);
  font-weight: 700;
}

.search-trigger {
  display: flex;
  width: 230px;
  height: 40px;
  align-items: center;
  gap: 9px;
  padding: 0 9px 0 13px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.7);
  box-shadow: var(--shadow-xs);
  color: var(--muted-2);
  font-size: 12px;
  transition:
    border-color 0.2s ease,
    box-shadow 0.2s ease,
    background 0.2s ease;
}

.search-trigger:hover {
  border-color: rgba(88, 86, 232, 0.23);
  background: #fff;
  box-shadow: var(--shadow-sm);
}

.search-trigger > svg {
  width: 15px;
  height: 15px;
  flex: 0 0 auto;
  color: var(--muted);
}

.search-trigger-text {
  min-width: 0;
  flex: 1;
  overflow: hidden;
  text-align: left;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.search-trigger kbd {
  display: inline-flex;
  height: 24px;
  align-items: center;
  gap: 2px;
  padding: 0 6px;
  border: 1px solid rgba(18, 29, 71, 0.09);
  border-radius: 7px;
  background: #f7f8fc;
  color: var(--muted);
  font-family: var(--font-display);
  font-size: 9px;
  font-weight: 700;
}

.search-trigger kbd svg {
  width: 10px;
  height: 10px;
}

.service-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 7px 10px;
  border: 1px solid rgba(15, 180, 147, 0.1);
  border-radius: 999px;
  background: rgba(226, 249, 243, 0.65);
  color: #078c72;
  font-size: 10.5px;
  font-weight: 700;
  white-space: nowrap;
}

.service-chip i {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #15b899;
  box-shadow: 0 0 0 3px rgba(21, 184, 153, 0.14);
  animation: status-breathe 2.8s ease-in-out infinite;
}

@keyframes status-breathe {
  50% {
    box-shadow: 0 0 0 5px rgba(21, 184, 153, 0.04);
    opacity: 0.72;
  }
}

.profile-wrap {
  position: relative;
}

.profile-trigger {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 3px 5px 3px 3px;
  border-radius: 13px;
  background: transparent;
  transition: background 0.2s ease;
}

.profile-trigger:hover {
  background: rgba(255, 255, 255, 0.75);
}

.profile-trigger-copy {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  line-height: 1.32;
}

.profile-trigger-copy strong {
  color: var(--ink-2);
  font-size: 12px;
  font-weight: 700;
}

.profile-trigger-copy small {
  color: var(--muted-2);
  font-size: 9.5px;
}

.profile-trigger > svg {
  width: 14px;
  height: 14px;
  color: var(--muted-2);
  transition: transform 0.25s var(--ease);
}

.profile-trigger > svg.rotated {
  transform: rotate(180deg);
}

.profile-menu {
  position: absolute;
  z-index: 70;
  top: calc(100% + 10px);
  right: 0;
  width: 252px;
  padding: 12px;
  border: 1px solid rgba(255, 255, 255, 0.9);
  border-radius: 18px;
  background: rgba(255, 255, 255, 0.98);
  box-shadow: var(--shadow-lg);
}

.profile-menu-head {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 5px 5px 12px;
}

.profile-menu-head > div {
  display: flex;
  min-width: 0;
  flex-direction: column;
  line-height: 1.35;
}

.profile-menu-head strong {
  font-size: 13px;
  font-weight: 750;
}

.profile-menu-head small {
  margin-top: 2px;
  color: var(--muted);
  font-size: 10.5px;
}

.profile-menu-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 0 3px 9px;
  padding: 9px 10px;
  border: 1px solid var(--line);
  border-radius: 11px;
  background: #f8f9fd;
  color: var(--muted);
  font-size: 11px;
}

.profile-menu-meta span {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.profile-menu-meta svg {
  width: 14px;
  height: 14px;
}

.profile-menu-meta strong {
  color: #078c72;
  font-size: 11px;
  font-weight: 700;
}

.profile-menu-item {
  display: flex;
  width: 100%;
  height: 38px;
  align-items: center;
  gap: 8px;
  padding: 0 10px;
  border-radius: 10px;
  background: transparent;
  color: var(--ink-2);
  font-size: 12px;
  font-weight: 600;
  text-align: left;
  transition: background 0.18s ease;
}

.profile-menu-item svg {
  width: 15px;
  height: 15px;
}

.profile-menu-item:hover {
  background: #f2f3fa;
}

.profile-menu-item.danger {
  color: var(--rose);
}

.profile-menu-item.danger:hover {
  background: var(--rose-soft);
}

.main-content {
  width: 100%;
  max-width: 1660px;
  flex: 1;
  margin: 0 auto;
  padding: clamp(24px, 2.7vw, 38px) clamp(18px, 3vw, 40px) 48px;
}

.main-content--flush {
  max-width: none;
  padding: 20px clamp(14px, 2.2vw, 28px) 24px;
}

.mobile-close {
  color: rgba(255, 255, 255, 0.8);
}

.sidebar-scrim {
  position: fixed;
  z-index: 50;
  inset: 0;
  background: rgba(6, 11, 30, 0.52);
  backdrop-filter: blur(3px);
}

.scrim-enter-active,
.scrim-leave-active {
  transition: opacity 0.25s ease;
}

.scrim-enter-from,
.scrim-leave-to {
  opacity: 0;
}

@media (max-width: 1240px) {
  .profile-trigger-copy {
    display: none;
  }

  .search-trigger {
    width: 190px;
  }
}

@media (max-width: 1024px) {
  .sidebar,
  .sidebar-collapsed .sidebar {
    width: 280px;
    padding: 24px 16px 18px;
    transform: translateX(-100%);
  }

  .mobile-open .sidebar {
    transform: translateX(0);
  }

  .sidebar-collapsed .sidebar-brand {
    justify-content: space-between;
    padding: 2px 8px 0;
  }

  .sidebar-collapsed .nav-item {
    justify-content: flex-start;
    padding: 0 12px;
  }

  .main-area,
  .sidebar-collapsed .main-area {
    margin-left: 0;
  }

  .topbar-collapse {
    display: none;
  }

  .topbar-menu-mobile {
    display: inline-flex;
  }

  .crumbs {
    margin-left: 4px;
  }
}

@media (max-width: 860px) {
  .search-trigger {
    width: 40px;
    justify-content: center;
    padding: 0;
  }

  .search-trigger-text,
  .search-trigger kbd,
  .service-chip {
    display: none;
  }
}

@media (max-width: 560px) {
  .topbar {
    padding: 0 16px;
  }

  .crumbs span,
  .crumbs svg {
    display: none;
  }

  .crumbs {
    margin-left: 0;
  }

  .main-content {
    padding: 22px 15px 36px;
  }

  .main-content--flush {
    padding: 12px 10px 16px;
  }

  .profile-trigger > svg {
    display: none;
  }
}
</style>

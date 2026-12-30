<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowRight,
  BookOpenText,
  CornerDownLeft,
  FilePlus2,
  LayoutDashboard,
  LogOut,
  MessageSquarePlus,
  Search,
  Sparkles,
  Ticket,
  UsersRound,
  X,
} from 'lucide-vue-next'
import type { Component } from 'vue'

import { useAuthStore } from '@/stores/auth'
import {
  hasNativeDialog,
  isTopOverlay,
  pushOverlay,
  removeOverlay,
} from '@/utils/overlay'

interface Command {
  id: string
  group: string
  label: string
  description: string
  keywords: string
  icon: Component
  run: () => void | Promise<unknown>
}

const props = defineProps<{ modelValue: boolean }>()
const emit = defineEmits<{ 'update:modelValue': [value: boolean] }>()

const router = useRouter()
const auth = useAuthStore()
const query = ref('')
const selectedIndex = ref(0)
const inputRef = ref<HTMLInputElement | null>(null)
const overlayId = Symbol('command-palette')
let overlayRegistered = false

const commands = computed<Command[]>(() => {
  const list: Command[] = [
    {
      id: 'dashboard',
      group: '页面',
      label: '工作台',
      description: '总览工单状态、知识库与最近动态',
      keywords: 'dashboard home 首页 总览',
      icon: LayoutDashboard,
      run: () => router.push('/dashboard'),
    },
    {
      id: 'tickets',
      group: '页面',
      label: '工单中心',
      description: '筛选、处理并跟踪工单全流程',
      keywords: 'ticket 工单 列表',
      icon: Ticket,
      run: () => router.push('/tickets'),
    },
    {
      id: 'knowledge',
      group: '页面',
      label: '知识库',
      description: '管理可供 AI 检索的运维知识',
      keywords: 'knowledge 文档 资料 RAG',
      icon: BookOpenText,
      run: () => router.push('/knowledge'),
    },
    {
      id: 'assistant',
      group: '页面',
      label: 'AI 助手',
      description: '基于知识库与历史工单进行智能问答',
      keywords: 'chat ai 对话 copilot',
      icon: Sparkles,
      run: () => router.push('/assistant'),
    },
  ]

  if (auth.hasPerm('ticket:create')) {
    list.push({
      id: 'new-ticket',
      group: '快捷操作',
      label: '新建工单',
      description: '录入一个故障并提交处理',
      keywords: 'create ticket 新建 提交 工单',
      icon: FilePlus2,
      run: () => router.push({ path: '/tickets', query: { create: '1' } }),
    })
  }
  if (auth.hasPerm('knowledge:write')) {
    list.push({
      id: 'new-knowledge',
      group: '快捷操作',
      label: '新增知识文档',
      description: '录入文本或上传 Markdown / TXT / PDF',
      keywords: 'upload text 新建 上传 知识',
      icon: BookOpenText,
      run: () => router.push({ path: '/knowledge', query: { create: '1' } }),
    })
  }
  if (auth.hasPerm('chat:use')) {
    list.push({
      id: 'new-chat',
      group: '快捷操作',
      label: '开启新对话',
      description: '向运维 Copilot 提出一个新问题',
      keywords: 'new chat 新会话 提问',
      icon: MessageSquarePlus,
      run: () => router.push({ path: '/assistant', query: { new: '1' } }),
    })
  }
  if (auth.hasPerm('user:manage')) {
    list.push({
      id: 'users',
      group: '页面',
      label: '用户管理',
      description: '为新成员开通账号并分配角色',
      keywords: 'user 成员 角色 账号',
      icon: UsersRound,
      run: () => router.push('/users'),
    })
  }
  list.push({
    id: 'logout',
    group: '账号',
    label: '退出登录',
    description: '结束当前会话并返回登录页',
    keywords: 'logout 退出 注销',
    icon: LogOut,
    run: async () => {
      await auth.logout()
      await router.push('/login')
    },
  })
  return list
})

const filtered = computed(() => {
  const term = query.value.trim().toLowerCase()
  if (!term) return commands.value
  return commands.value.filter((item) =>
    `${item.label} ${item.description} ${item.keywords}`.toLowerCase().includes(term),
  )
})

const grouped = computed(() => {
  const groups: { name: string; items: { command: Command; index: number }[] }[] = []
  filtered.value.forEach((command) => {
    let group = groups.find((item) => item.name === command.group)
    if (!group) {
      group = { name: command.group, items: [] }
      groups.push(group)
    }
    group.items.push({ command, index: filtered.value.indexOf(command) })
  })
  return groups
})

function close(): void {
  emit('update:modelValue', false)
}

async function execute(command?: Command): Promise<void> {
  const target = command ?? filtered.value[selectedIndex.value]
  if (!target) return
  close()
  await target.run()
}

function onKeydown(event: KeyboardEvent): void {
  if (!props.modelValue) return
  if (event.key === 'Escape') {
    if (!isTopOverlay(overlayId) || hasNativeDialog()) return
    event.preventDefault()
    close()
  } else if (event.key === 'ArrowDown') {
    event.preventDefault()
    if (filtered.value.length) {
      selectedIndex.value = (selectedIndex.value + 1) % filtered.value.length
    }
  } else if (event.key === 'ArrowUp') {
    event.preventDefault()
    if (filtered.value.length) {
      selectedIndex.value =
        (selectedIndex.value - 1 + filtered.value.length) % filtered.value.length
    }
  } else if (event.key === 'Enter') {
    event.preventDefault()
    void execute()
  }
}

watch(query, () => {
  selectedIndex.value = 0
})

watch(
  () => props.modelValue,
  async (open) => {
    document.body.classList.toggle('is-locked', open)
    if (open) {
      if (!overlayRegistered) {
        pushOverlay(overlayId)
        overlayRegistered = true
      }
      query.value = ''
      selectedIndex.value = 0
      window.addEventListener('keydown', onKeydown)
      await nextTick()
      inputRef.value?.focus()
    } else {
      if (overlayRegistered) {
        removeOverlay(overlayId)
        overlayRegistered = false
      }
      window.removeEventListener('keydown', onKeydown)
    }
  },
)

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
  document.body.classList.remove('is-locked')
  if (overlayRegistered) removeOverlay(overlayId)
})
</script>

<template>
  <Teleport to="body">
    <Transition name="modal">
      <div
        v-if="modelValue"
        class="palette-backdrop"
        role="presentation"
        @click.self="close"
      >
        <section
          class="palette-panel"
          role="dialog"
          aria-modal="true"
          aria-label="全局搜索与快捷操作"
        >
          <div class="palette-search">
            <Search />
            <input
              ref="inputRef"
              v-model="query"
              type="text"
              placeholder="搜索页面或操作…"
              aria-label="搜索页面或操作"
              autocomplete="off"
            />
            <button type="button" class="palette-close" aria-label="关闭" @click="close">
              <X />
            </button>
          </div>

          <div class="palette-results">
            <template v-if="filtered.length">
              <div v-for="group in grouped" :key="group.name" class="palette-group">
                <p class="palette-group-label">{{ group.name }}</p>
                <button
                  v-for="{ command, index } in group.items"
                  :key="command.id"
                  type="button"
                  class="palette-item"
                  :class="{ selected: index === selectedIndex }"
                  @mouseenter="selectedIndex = index"
                  @click="execute(command)"
                >
                  <span class="palette-icon">
                    <component :is="command.icon" />
                  </span>
                  <span class="palette-copy">
                    <strong>{{ command.label }}</strong>
                    <small>{{ command.description }}</small>
                  </span>
                  <ArrowRight class="palette-arrow" />
                </button>
              </div>
            </template>
            <div v-else class="palette-empty">
              <div class="palette-empty-icon"><Search /></div>
              <strong>没有找到匹配项</strong>
              <p>换一个关键词试试，例如「工单」或「知识库」。</p>
            </div>
          </div>

          <footer class="palette-footer">
            <span><kbd>↑</kbd><kbd>↓</kbd> 选择</span>
            <span><kbd><CornerDownLeft /></kbd> 打开</span>
            <span><kbd>Esc</kbd> 关闭</span>
            <em>Aurora Command</em>
          </footer>
        </section>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.palette-backdrop {
  position: fixed;
  z-index: 1400;
  inset: 0;
  display: flex;
  align-items: flex-start;
  justify-content: center;
  padding: 11vh 18px 24px;
  background: rgba(7, 12, 34, 0.52);
  backdrop-filter: blur(9px);
}

.palette-panel {
  display: flex;
  width: min(100%, 640px);
  max-height: min(640px, 78dvh);
  flex-direction: column;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.88);
  border-radius: 24px;
  background: rgba(252, 252, 255, 0.985);
  box-shadow:
    0 46px 130px -34px rgba(4, 9, 33, 0.72),
    inset 0 1px 0 #fff;
}

.palette-search {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 17px 18px 17px 22px;
  border-bottom: 1px solid var(--line);
}

.palette-search > svg {
  width: 20px;
  height: 20px;
  flex: 0 0 auto;
  color: var(--primary);
}

.palette-search input {
  min-width: 0;
  flex: 1;
  border: 0;
  background: transparent;
  color: var(--ink);
  font-size: 16px;
  font-weight: 600;
  outline: none;
}

.palette-search input::placeholder {
  color: var(--muted-2);
  font-weight: 500;
}

.palette-close {
  display: inline-flex;
  width: 32px;
  height: 32px;
  align-items: center;
  justify-content: center;
  border-radius: 9px;
  background: #f1f3f9;
  color: var(--muted);
}

.palette-close:hover {
  background: var(--rose-soft);
  color: var(--rose);
}

.palette-close svg {
  width: 15px;
  height: 15px;
}

.palette-results {
  flex: 1;
  overflow-y: auto;
  padding: 12px 12px 16px;
}

.palette-group + .palette-group {
  margin-top: 10px;
}

.palette-group-label {
  padding: 8px 12px 6px;
  color: var(--muted-2);
  font-size: 10px;
  font-weight: 800;
  letter-spacing: 0.12em;
  text-transform: uppercase;
}

.palette-item {
  display: flex;
  width: 100%;
  align-items: center;
  gap: 12px;
  padding: 10px 12px;
  border: 1px solid transparent;
  border-radius: 14px;
  background: transparent;
  text-align: left;
  transition:
    background 0.15s ease,
    border-color 0.15s ease;
}

.palette-item.selected {
  border-color: rgba(88, 86, 232, 0.12);
  background: linear-gradient(90deg, rgba(88, 86, 232, 0.085), rgba(88, 86, 232, 0.025));
}

.palette-icon {
  display: inline-flex;
  width: 38px;
  height: 38px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: #fff;
  box-shadow: var(--shadow-xs);
  color: var(--primary);
}

.palette-icon svg {
  width: 18px;
  height: 18px;
}

.palette-copy {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  gap: 1px;
}

.palette-copy strong {
  color: var(--ink);
  font-size: 13px;
  font-weight: 700;
}

.palette-copy small {
  overflow: hidden;
  color: var(--muted);
  font-size: 11.5px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.palette-arrow {
  width: 15px;
  height: 15px;
  color: var(--muted-2);
  opacity: 0;
  transform: translateX(-4px);
  transition:
    opacity 0.15s ease,
    transform 0.2s var(--ease);
}

.palette-item.selected .palette-arrow {
  opacity: 1;
  transform: translateX(0);
}

.palette-empty {
  display: flex;
  align-items: center;
  flex-direction: column;
  padding: 48px 20px 54px;
  text-align: center;
}

.palette-empty-icon {
  display: flex;
  width: 56px;
  height: 56px;
  align-items: center;
  justify-content: center;
  margin-bottom: 14px;
  border-radius: 18px;
  background: var(--primary-soft);
  color: var(--primary);
}

.palette-empty-icon svg {
  width: 24px;
  height: 24px;
}

.palette-empty strong {
  font-size: 14px;
}

.palette-empty p {
  margin-top: 5px;
  color: var(--muted);
  font-size: 12px;
}

.palette-footer {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 10px 20px;
  border-top: 1px solid var(--line);
  background: rgba(246, 247, 252, 0.9);
  color: var(--muted);
  font-size: 11px;
}

.palette-footer span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.palette-footer kbd {
  display: inline-flex;
  min-width: 21px;
  height: 21px;
  align-items: center;
  justify-content: center;
  padding: 0 5px;
  border: 1px solid rgba(18, 29, 71, 0.1);
  border-bottom-width: 2px;
  border-radius: 6px;
  background: #fff;
  color: var(--ink-2);
  font-family: var(--font-display);
  font-size: 10px;
  font-weight: 700;
}

.palette-footer kbd svg {
  width: 11px;
  height: 11px;
}

.palette-footer em {
  margin-left: auto;
  color: var(--muted-2);
  font-style: normal;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

@media (max-width: 640px) {
  .palette-backdrop {
    padding: 8vh 12px 16px;
  }

  .palette-footer em {
    display: none;
  }
}
</style>

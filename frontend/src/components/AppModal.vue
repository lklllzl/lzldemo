<script setup lang="ts">
import { onBeforeUnmount, watch } from 'vue'
import { X } from 'lucide-vue-next'

import { hasNativeDialog, isTopOverlay, pushOverlay, removeOverlay } from '@/utils/overlay'

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    title: string
    subtitle?: string
    size?: 'sm' | 'md' | 'lg' | 'xl'
    closeOnBackdrop?: boolean
  }>(),
  {
    subtitle: '',
    size: 'md',
    closeOnBackdrop: true,
  },
)

const emit = defineEmits<{ 'update:modelValue': [value: boolean] }>()
const overlayId = Symbol('app-modal')
let overlayRegistered = false

function close(): void {
  emit('update:modelValue', false)
}

function onKeydown(event: KeyboardEvent): void {
  if (
    event.key === 'Escape' &&
    props.modelValue &&
    isTopOverlay(overlayId) &&
    !hasNativeDialog()
  ) {
    event.preventDefault()
    close()
  }
}

function syncLock(open: boolean): void {
  document.body.classList.toggle('is-locked', open)
  if (open) {
    if (!overlayRegistered) {
      pushOverlay(overlayId)
      overlayRegistered = true
    }
    window.addEventListener('keydown', onKeydown)
  } else {
    if (overlayRegistered) {
      removeOverlay(overlayId)
      overlayRegistered = false
    }
    window.removeEventListener('keydown', onKeydown)
  }
}

watch(
  () => props.modelValue,
  (open) => syncLock(open),
  { immediate: true },
)

onBeforeUnmount(() => {
  document.body.classList.remove('is-locked')
  window.removeEventListener('keydown', onKeydown)
  if (overlayRegistered) removeOverlay(overlayId)
})
</script>

<template>
  <Teleport to="body">
    <Transition name="modal">
      <div
        v-if="modelValue"
        class="modal-backdrop"
        role="presentation"
        @click.self="closeOnBackdrop && close()"
      >
        <section
          class="modal-panel"
          :class="`modal-panel--${size}`"
          role="dialog"
          aria-modal="true"
          :aria-label="title"
        >
          <header class="modal-header">
            <div class="modal-heading">
              <h2>{{ title }}</h2>
              <p v-if="subtitle">{{ subtitle }}</p>
            </div>
            <button type="button" class="icon-btn" aria-label="关闭弹窗" @click="close">
              <X />
            </button>
          </header>
          <div class="modal-body">
            <slot />
          </div>
          <footer v-if="$slots.footer" class="modal-footer">
            <slot name="footer" />
          </footer>
        </section>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.modal-backdrop {
  position: fixed;
  z-index: 1200;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 22px;
  background: rgba(8, 13, 35, 0.5);
  backdrop-filter: blur(7px);
}

.modal-panel {
  display: flex;
  max-height: calc(100dvh - 44px);
  width: min(100%, 560px);
  flex-direction: column;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.86);
  border-radius: 26px;
  background:
    linear-gradient(150deg, rgba(255, 255, 255, 0.99), rgba(249, 249, 255, 0.97));
  box-shadow:
    0 44px 120px -36px rgba(5, 10, 35, 0.62),
    inset 0 1px 0 #fff;
}

.modal-panel--sm {
  width: min(100%, 440px);
}

.modal-panel--lg {
  width: min(100%, 700px);
}

.modal-panel--xl {
  width: min(100%, 900px);
}

.modal-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
  padding: 25px 26px 18px;
}

.modal-heading h2 {
  font-size: 20px;
  font-weight: 780;
  letter-spacing: -0.03em;
  line-height: 1.3;
}

.modal-heading p {
  margin-top: 5px;
  color: var(--muted);
  font-size: 12.5px;
  line-height: 1.65;
}

.modal-body {
  flex: 1 1 auto;
  overflow-y: auto;
  padding: 4px 26px 26px;
}

.modal-footer {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  padding: 16px 26px 22px;
  border-top: 1px solid var(--line);
  background: rgba(250, 250, 255, 0.6);
}

@media (max-width: 640px) {
  .modal-backdrop {
    align-items: flex-end;
    padding: 0;
  }

  .modal-panel,
  .modal-panel--sm,
  .modal-panel--lg,
  .modal-panel--xl {
    width: 100%;
    max-height: 92dvh;
    border-radius: 24px 24px 0 0;
  }

  .modal-header {
    padding: 22px 20px 16px;
  }

  .modal-body {
    padding: 2px 20px 22px;
  }

  .modal-footer {
    padding: 14px 20px 20px;
  }
}
</style>

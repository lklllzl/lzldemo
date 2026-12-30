<script setup lang="ts">
import { onBeforeUnmount, watch } from 'vue'
import { X } from 'lucide-vue-next'

import { hasNativeDialog, isTopOverlay, pushOverlay, removeOverlay } from '@/utils/overlay'

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    ariaLabel?: string
    width?: string
  }>(),
  {
    ariaLabel: '详情面板',
    width: 'min(700px, 100vw)',
  },
)

const emit = defineEmits<{ 'update:modelValue': [value: boolean] }>()
const overlayId = Symbol('app-drawer')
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
    <Transition name="drawer">
      <div
        v-if="modelValue"
        class="drawer-backdrop"
        role="presentation"
        @click.self="close"
      >
        <aside
          class="drawer-panel"
          role="dialog"
          aria-modal="true"
          :aria-label="ariaLabel"
          :style="{ width }"
        >
          <button type="button" class="drawer-close icon-btn" aria-label="关闭面板" @click="close">
            <X />
          </button>
          <slot />
        </aside>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.drawer-backdrop {
  position: fixed;
  z-index: 1000;
  inset: 0;
  display: flex;
  justify-content: flex-end;
  background: rgba(8, 13, 35, 0.44);
  backdrop-filter: blur(5px);
}

.drawer-panel {
  position: relative;
  display: flex;
  height: 100%;
  max-width: 100vw;
  flex-direction: column;
  overflow-y: auto;
  background:
    radial-gradient(680px 300px at 96% -4%, rgba(110, 99, 255, 0.13), transparent 64%),
    linear-gradient(180deg, #fbfcff 0%, #f4f6fc 100%);
  box-shadow: -30px 0 90px -28px rgba(4, 9, 32, 0.55);
}

.drawer-close {
  position: absolute;
  z-index: 3;
  top: 20px;
  right: 22px;
  border-color: rgba(18, 29, 71, 0.07);
  background: rgba(255, 255, 255, 0.7);
  backdrop-filter: blur(10px);
}

@media (max-width: 640px) {
  .drawer-close {
    top: 14px;
    right: 14px;
  }
}
</style>

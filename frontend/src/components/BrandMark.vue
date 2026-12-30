<script setup lang="ts">
withDefaults(
  defineProps<{
    title?: string
    subtitle?: string
    tone?: 'light' | 'dark'
    compact?: boolean
  }>(),
  {
    title: 'Aurora Ops',
    subtitle: '智能运维工作台',
    tone: 'dark',
    compact: false,
  },
)
</script>

<template>
  <div class="brand" :class="[`brand--${tone}`, { 'brand--compact': compact }]">
    <span class="brand-mark" aria-hidden="true">
      <svg viewBox="0 0 40 40" fill="none">
        <path
          d="M10.5 27.5C11.5 18.2 15.2 12 20 12C24.8 12 28.5 18.2 29.5 27.5"
          stroke="white"
          stroke-width="2.6"
          stroke-linecap="round"
        />
        <path
          d="M14.6 23H25.4"
          stroke="white"
          stroke-width="2.6"
          stroke-linecap="round"
        />
        <circle cx="20" cy="28.5" r="2.1" fill="white" />
        <circle cx="30.8" cy="12.2" r="1.5" fill="white" fill-opacity=".72" />
      </svg>
    </span>
    <span v-if="!compact" class="brand-copy">
      <strong>{{ title }}</strong>
      <small>{{ subtitle }}</small>
    </span>
  </div>
</template>

<style scoped>
.brand {
  display: inline-flex;
  align-items: center;
  gap: 12px;
  min-width: 0;
}

.brand-mark {
  position: relative;
  display: inline-flex;
  width: 42px;
  height: 42px;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  border: 1px solid rgba(255, 255, 255, 0.25);
  border-radius: 14px;
  background:
    radial-gradient(circle at 22% 14%, rgba(255, 255, 255, 0.45), transparent 38%),
    linear-gradient(140deg, #706cff 0%, #5b57ea 42%, #26c5b3 115%);
  box-shadow:
    0 14px 30px -12px rgba(77, 74, 225, 0.68),
    inset 0 1px 0 rgba(255, 255, 255, 0.35);
}

.brand-mark::after {
  position: absolute;
  right: -12px;
  bottom: -14px;
  width: 34px;
  height: 34px;
  border: 1px solid rgba(255, 255, 255, 0.22);
  border-radius: 50%;
  content: '';
}

.brand-mark svg {
  width: 30px;
  height: 30px;
}

.brand-copy {
  display: flex;
  min-width: 0;
  flex-direction: column;
  gap: 1px;
  line-height: 1.25;
}

.brand-copy strong {
  font-size: 17px;
  font-weight: 800;
  letter-spacing: -0.035em;
  white-space: nowrap;
}

.brand-copy small {
  color: var(--muted);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.14em;
  white-space: nowrap;
}

.brand--light .brand-copy strong {
  color: #fff;
}

.brand--light .brand-copy small {
  color: rgba(220, 225, 255, 0.56);
}

.brand--compact .brand-mark {
  width: 38px;
  height: 38px;
  border-radius: 12px;
}
</style>

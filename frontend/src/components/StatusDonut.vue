<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  segments: { label: string; value: number; color: string }[]
  centerLabel?: string
}>()

const radius = 54
const circumference = 2 * Math.PI * radius
const total = computed(() => props.segments.reduce((sum, item) => sum + item.value, 0))

const rendered = computed(() => {
  let offset = 0
  return props.segments.map((item) => {
    const fraction = total.value > 0 ? item.value / total.value : 0
    const length = Math.max(0, fraction * circumference - (fraction > 0 ? 4 : 0))
    const segment = {
      ...item,
      length,
      dashOffset: -offset,
      visible: fraction > 0,
    }
    offset += fraction * circumference
    return segment
  })
})
</script>

<template>
  <div class="donut">
    <svg viewBox="0 0 140 140" role="img" :aria-label="`工单状态分布，共 ${total} 个`">
      <defs>
        <linearGradient id="donut-track" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stop-color="#e9ecf6" />
          <stop offset="100%" stop-color="#f4f6fb" />
        </linearGradient>
      </defs>
      <circle
        cx="70"
        cy="70"
        :r="radius"
        fill="none"
        stroke="url(#donut-track)"
        stroke-width="13"
      />
      <circle
        v-for="segment in rendered"
        v-show="segment.visible"
        :key="segment.label"
        cx="70"
        cy="70"
        :r="radius"
        fill="none"
        :stroke="segment.color"
        stroke-width="13"
        stroke-linecap="round"
        :stroke-dasharray="`${segment.length} ${circumference - segment.length}`"
        :stroke-dashoffset="segment.dashOffset"
        transform="rotate(-90 70 70)"
        class="donut-segment"
      />
    </svg>
    <div class="donut-center">
      <strong class="num">{{ total }}</strong>
      <span>{{ centerLabel || '工单总数' }}</span>
    </div>
  </div>
</template>

<style scoped>
.donut {
  position: relative;
  width: 150px;
  height: 150px;
  flex: 0 0 auto;
}

.donut svg {
  width: 100%;
  height: 100%;
  overflow: visible;
  filter: drop-shadow(0 10px 14px rgba(31, 42, 92, 0.08));
}

.donut-segment {
  transition:
    stroke-dasharray 0.7s var(--ease),
    stroke-dashoffset 0.7s var(--ease);
}

.donut-center {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-direction: column;
  gap: 0;
}

.donut-center strong {
  color: var(--ink);
  font-size: 27px;
  font-weight: 800;
  letter-spacing: -0.04em;
  line-height: 1.1;
}

.donut-center span {
  margin-top: 3px;
  color: var(--muted-2);
  font-size: 10px;
  font-weight: 600;
  letter-spacing: 0.03em;
}
</style>

<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    points: { label: string; value: number; fullLabel?: string }[]
    color?: string
  }>(),
  { color: '#5856e8' },
)

const maxValue = computed(() => Math.max(1, ...props.points.map((item) => item.value)))
const hasData = computed(() => props.points.some((item) => item.value > 0))
</script>

<template>
  <div class="trend-chart" :class="{ 'has-data': hasData }">
    <div class="trend-grid" aria-hidden="true">
      <span v-for="line in 4" :key="line" />
    </div>
    <div class="trend-bars">
      <div v-for="(point, index) in points" :key="`${point.label}-${index}`" class="trend-item">
        <div class="trend-track">
          <div
            class="trend-bar-wrap"
            :style="{
              height:
                point.value > 0
                  ? `${Math.max(9, (point.value / maxValue) * 100)}%`
                  : '3px',
            }"
          >
            <span class="trend-value num" :class="{ visible: point.value > 0 }">
              {{ point.value }}
            </span>
            <span
              class="trend-bar"
              :style="{ '--bar-color': color }"
              :title="`${point.fullLabel || point.label}：${point.value} 个工单`"
            />
          </div>
        </div>
        <span class="trend-label">{{ point.label }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.trend-chart {
  position: relative;
  height: 190px;
  padding: 26px 4px 0;
}

.trend-grid {
  position: absolute;
  top: 26px;
  right: 0;
  bottom: 25px;
  left: 0;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  pointer-events: none;
}

.trend-grid span {
  width: 100%;
  border-top: 1px dashed rgba(24, 34, 80, 0.075);
}

.trend-bars {
  position: relative;
  z-index: 1;
  display: flex;
  height: 100%;
  align-items: stretch;
  gap: clamp(8px, 2.4vw, 20px);
}

.trend-item {
  display: flex;
  min-width: 0;
  flex: 1;
  flex-direction: column;
  justify-content: flex-end;
  gap: 8px;
}

.trend-track {
  position: relative;
  display: flex;
  height: calc(100% - 26px);
  align-items: flex-end;
  justify-content: center;
}

.trend-bar-wrap {
  position: relative;
  display: flex;
  width: min(34px, 72%);
  flex-direction: column;
  justify-content: flex-end;
}

.trend-bar {
  display: block;
  width: 100%;
  height: 100%;
  border-radius: 9px 9px 4px 4px;
  background:
    linear-gradient(180deg, rgba(255, 255, 255, 0.24), transparent 48%),
    linear-gradient(180deg, color-mix(in srgb, var(--bar-color) 82%, white), var(--bar-color));
  box-shadow: 0 10px 18px -12px color-mix(in srgb, var(--bar-color) 64%, transparent);
  transition:
    height 0.6s var(--ease),
    filter 0.2s ease;
}

.trend-item:hover .trend-bar {
  filter: saturate(1.15) brightness(1.04);
}

.trend-value {
  position: absolute;
  bottom: calc(100% + 5px);
  left: 50%;
  color: var(--ink-2);
  font-size: 10.5px;
  font-weight: 800;
  opacity: 0;
  transform: translateX(-50%);
  transition: opacity 0.2s ease;
}

.trend-value.visible {
  opacity: 1;
}

.trend-item {
  position: relative;
}

.trend-label {
  height: 18px;
  color: var(--muted-2);
  font-size: 10.5px;
  font-weight: 600;
  text-align: center;
  white-space: nowrap;
}

.trend-chart::after {
  position: absolute;
  top: 44%;
  left: 50%;
  color: var(--muted-2);
  content: '暂无本周工单数据';
  font-size: 12px;
  opacity: 0;
  pointer-events: none;
  transform: translate(-50%, -50%);
}

.trend-chart:not(.has-data)::after {
  opacity: 1;
}
</style>

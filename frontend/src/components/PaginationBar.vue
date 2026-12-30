<script setup lang="ts">
import { computed } from 'vue'
import { ChevronLeft, ChevronRight } from 'lucide-vue-next'

const props = withDefaults(
  defineProps<{
    page: number
    pageSize: number
    total: number
  }>(),
  {},
)

const emit = defineEmits<{ 'update:page': [page: number] }>()

const totalPages = computed(() => Math.max(1, Math.ceil(props.total / props.pageSize)))

const items = computed<(number | string)[]>(() => {
  const pages = totalPages.value
  if (pages <= 7) return Array.from({ length: pages }, (_, i) => i + 1)
  const current = props.page
  const result: (number | string)[] = [1]
  if (current > 4) result.push('left-dots')
  const start = Math.max(2, current - 1)
  const end = Math.min(pages - 1, current + 1)
  for (let p = start; p <= end; p += 1) result.push(p)
  if (current < pages - 3) result.push('right-dots')
  result.push(pages)
  return result
})

const rangeStart = computed(() =>
  props.total === 0 ? 0 : (props.page - 1) * props.pageSize + 1,
)
const rangeEnd = computed(() => Math.min(props.total, props.page * props.pageSize))

function go(page: number): void {
  if (page < 1 || page > totalPages.value || page === props.page) return
  emit('update:page', page)
}
</script>

<template>
  <div class="pagination-bar">
    <span class="pagination-info">
      第 <strong class="num">{{ rangeStart }}–{{ rangeEnd }}</strong> 条，共
      <strong class="num">{{ total }}</strong> 条
    </span>
    <div v-if="totalPages > 1" class="pagination-controls">
      <button
        type="button"
        class="page-btn page-arrow"
        :disabled="page <= 1"
        aria-label="上一页"
        @click="go(page - 1)"
      >
        <ChevronLeft />
      </button>
      <template v-for="item in items" :key="item">
        <span v-if="typeof item === 'string'" class="page-dots">···</span>
        <button
          v-else
          type="button"
          class="page-btn num"
          :class="{ active: item === page }"
          :aria-current="item === page ? 'page' : undefined"
          @click="go(item)"
        >
          {{ item }}
        </button>
      </template>
      <button
        type="button"
        class="page-btn page-arrow"
        :disabled="page >= totalPages"
        aria-label="下一页"
        @click="go(page + 1)"
      >
        <ChevronRight />
      </button>
    </div>
  </div>
</template>

<style scoped>
.pagination-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 16px 22px 20px;
  border-top: 1px solid var(--line);
}

.pagination-info {
  color: var(--muted);
  font-size: 12px;
  white-space: nowrap;
}

.pagination-info strong {
  color: var(--ink-2);
  font-weight: 750;
}

.pagination-controls {
  display: flex;
  align-items: center;
  gap: 5px;
}

.page-btn {
  display: inline-flex;
  width: 34px;
  height: 34px;
  align-items: center;
  justify-content: center;
  border: 1px solid transparent;
  border-radius: 10px;
  background: transparent;
  color: var(--muted);
  font-size: 12.5px;
  font-weight: 650;
  transition:
    background 0.18s ease,
    color 0.18s ease,
    border-color 0.18s ease;
}

.page-btn:hover:not(:disabled):not(.active) {
  background: var(--primary-soft);
  color: var(--primary-strong);
}

.page-btn.active {
  border-color: rgba(255, 255, 255, 0.4);
  background: linear-gradient(135deg, #6662f2, #4c48d8);
  box-shadow: 0 9px 18px -9px rgba(80, 78, 225, 0.64);
  color: #fff;
}

.page-btn:disabled {
  cursor: not-allowed;
  opacity: 0.35;
}

.page-arrow {
  border-color: var(--line);
  background: rgba(255, 255, 255, 0.7);
}

.page-arrow svg {
  width: 15px;
  height: 15px;
}

.page-dots {
  width: 26px;
  color: var(--muted-2);
  font-size: 11px;
  text-align: center;
}

@media (max-width: 640px) {
  .pagination-bar {
    align-items: flex-start;
    flex-direction: column;
    padding: 14px 16px 18px;
  }
}
</style>

<script setup lang="ts">
import { computed } from 'vue'

import type { FaultType } from '@/types'
import { faultTypeMeta } from '@/utils/labels'

const props = withDefaults(defineProps<{ category: FaultType; iconOnly?: boolean }>(), {
  iconOnly: false,
})

const meta = computed(() => faultTypeMeta[props.category])
</script>

<template>
  <span v-if="iconOnly" class="category-icon" :style="{ '--cat-color': meta.color }">
    <component :is="meta.icon" />
  </span>
  <span v-else class="category-tag">
    <span class="cat-dot" :style="{ '--cat-color': meta.color }">
      <component :is="meta.icon" />
    </span>
    {{ meta.label }}
  </span>
</template>

<style scoped>
.category-icon {
  display: inline-flex;
  width: 30px;
  height: 30px;
  align-items: center;
  justify-content: center;
  border-radius: 10px;
  background: color-mix(in srgb, var(--cat-color) 11%, white);
  color: var(--cat-color);
}

.category-icon svg {
  width: 15px;
  height: 15px;
}
</style>

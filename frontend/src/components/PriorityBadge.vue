<script setup lang="ts">
import { computed } from 'vue'

import type { TicketPriority } from '@/types'
import { priorityMeta } from '@/utils/labels'

const props = withDefaults(
  defineProps<{ priority: TicketPriority; showLabel?: boolean }>(),
  { showLabel: true },
)

const meta = computed(() => priorityMeta[props.priority])
</script>

<template>
  <span class="priority" :class="meta.tone">
    {{ priority }}
    <template v-if="showLabel">· {{ meta.label }}</template>
  </span>
</template>

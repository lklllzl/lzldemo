<script setup lang="ts">
import { computed } from 'vue'

import type { TicketStatus } from '@/types'
import { ticketStatusMeta } from '@/utils/labels'

const props = defineProps<{ status: TicketStatus }>()

const meta = computed(() => ticketStatusMeta[props.status])
</script>

<template>
  <span class="pill" :class="meta.tone">
    <component :is="meta.icon" :class="{ 'status-spin': status === 'processing' }" />
    {{ meta.label }}
  </span>
</template>

<style scoped>
.status-spin {
  animation: slow-spin 3.6s linear infinite;
}
</style>

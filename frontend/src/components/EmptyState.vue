<script setup lang="ts">
import type { Component } from 'vue'

defineProps<{
  icon: Component
  title: string
  description?: string
  actionText?: string
}>()

defineEmits<{ action: [] }>()
</script>

<template>
  <div class="empty-state">
    <div class="empty-orb">
      <component :is="icon" />
    </div>
    <h3>{{ title }}</h3>
    <p v-if="description">{{ description }}</p>
    <button v-if="actionText" type="button" class="btn btn-primary" @click="$emit('action')">
      {{ actionText }}
    </button>
    <slot />
  </div>
</template>

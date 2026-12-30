<script setup lang="ts">
import { computed } from 'vue'

import { renderMarkdown } from '@/utils/markdown'

const props = defineProps<{ content: string }>()

const html = computed(() => renderMarkdown(props.content))
</script>

<template>
  <div class="md-content" v-html="html" />
</template>

<style scoped>
.md-content {
  color: var(--ink-2);
  font-size: 13.5px;
  line-height: 1.82;
  overflow-wrap: anywhere;
}

.md-content :deep(*:first-child) {
  margin-top: 0;
}

.md-content :deep(*:last-child) {
  margin-bottom: 0;
}

.md-content :deep(p) {
  margin: 0 0 11px;
}

.md-content :deep(h1),
.md-content :deep(h2),
.md-content :deep(h3),
.md-content :deep(h4) {
  margin: 20px 0 9px;
  color: var(--ink);
  font-weight: 760;
  letter-spacing: -0.02em;
  line-height: 1.45;
}

.md-content :deep(h1) {
  font-size: 19px;
}

.md-content :deep(h2) {
  font-size: 17px;
}

.md-content :deep(h3),
.md-content :deep(h4) {
  font-size: 14.5px;
}

.md-content :deep(strong) {
  color: var(--ink);
  font-weight: 750;
}

.md-content :deep(a) {
  color: var(--primary-strong);
  font-weight: 600;
  text-decoration: underline;
  text-decoration-color: rgba(88, 86, 232, 0.3);
  text-underline-offset: 3px;
}

.md-content :deep(ul),
.md-content :deep(ol) {
  margin: 0 0 12px;
  padding-left: 1.35em;
}

.md-content :deep(ul) {
  list-style: disc;
}

.md-content :deep(ol) {
  list-style: decimal;
}

.md-content :deep(li) {
  margin: 4px 0;
  padding-left: 2px;
}

.md-content :deep(li::marker) {
  color: var(--primary);
  font-weight: 700;
}

.md-content :deep(code) {
  padding: 2px 6px;
  border: 1px solid rgba(88, 86, 232, 0.1);
  border-radius: 6px;
  background: rgba(88, 86, 232, 0.07);
  color: #4b48c9;
  font-family: var(--font-mono);
  font-size: 0.88em;
}

.md-content :deep(pre) {
  margin: 12px 0;
  padding: 14px 16px;
  overflow-x: auto;
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 14px;
  background: #111834;
  box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.06);
}

.md-content :deep(pre code) {
  padding: 0;
  border: 0;
  border-radius: 0;
  background: transparent;
  color: #dce3ff;
  font-size: 12px;
  line-height: 1.7;
}

.md-content :deep(blockquote) {
  margin: 12px 0;
  padding: 9px 14px;
  border-left: 3px solid var(--primary);
  border-radius: 0 10px 10px 0;
  background: rgba(88, 86, 232, 0.055);
  color: var(--muted);
}

.md-content :deep(hr) {
  height: 1px;
  margin: 18px 0;
  border: 0;
  background: var(--line);
}

.md-content :deep(table) {
  width: 100%;
  margin: 12px 0;
  border-collapse: collapse;
  font-size: 12.5px;
}

.md-content :deep(th),
.md-content :deep(td) {
  padding: 8px 10px;
  border: 1px solid var(--line);
  text-align: left;
}

.md-content :deep(th) {
  background: rgba(88, 86, 232, 0.055);
  font-weight: 700;
}
</style>

<template>
  <header class="generation" :class="{ slow }">
    <span class="mark" aria-hidden="true"><n-icon size="21"><Pilot /></n-icon></span>
    <div>
      <strong role="status">{{ title }}</strong>
      <div class="detail">
        <span>{{ slow ? (received ? '仍在等待后续内容' : '模型尚未返回首字') : status }}</span>
        <span v-if="received">已接收 {{ received.toLocaleString() }} 字符</span>
        <span v-if="progress">{{ progress }}</span>
      </div>
    </div>
    <time>{{ Math.floor(seconds / 60) }}:{{ String(seconds % 60).padStart(2, '0') }}</time>
  </header>
</template>

<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { Pilot } from '@/components/icons'

const props = defineProps<{ title: string; status: string; received: number; progress?: string }>()
const start = Date.now()
const seconds = ref(0)
const lastChange = ref(0)
const timer = window.setInterval(() => { seconds.value = Math.floor((Date.now() - start) / 1000) }, 1000)
onUnmounted(() => clearInterval(timer))
watch(() => [props.received, props.status, props.title, props.progress], () => { lastChange.value = seconds.value })
const slow = computed(() => seconds.value - lastChange.value >= 25 && /首段|接收内容/.test(props.status))
</script>

<style scoped>
.generation { display:grid; grid-template-columns:auto minmax(0,1fr) auto; align-items:center; gap:12px; padding: 0 0 14px; border-bottom:1px solid var(--app-border); color:var(--app-text-primary) }
.mark { display:grid; place-items:center; width:38px; height:38px; border-radius:12px; background:var(--color-brand-light); color:var(--color-brand) }
strong { font-size:var(--font-size-body); font-weight:var(--font-weight-strong) }
time,.detail { font-size:var(--font-size-caption); color:var(--app-text-muted); font-variant-numeric:tabular-nums }
.detail { margin-top:4px; display:flex; gap:3px 14px; flex-wrap:wrap }
.slow .detail span:first-child { color:var(--color-warning) }
</style>

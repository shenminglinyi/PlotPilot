<template>
  <div class="stages">
    <section v-for="item in items" :key="item.key" :class="{ active: item.active }">
      <button type="button" :disabled="!item.hasBody" :aria-expanded="expanded(item)"
        @click="overrides[item.key] = !expanded(item)">
        <span class="dot" :class="{ done: item.done }"><Check v-if="item.done" /></span>
        <strong>{{ item.label }}</strong>
        <small>{{ item.done ? '已生成' : item.active ? '生成中' : item.hasBody ? '已接收' : '待生成' }}</small>
        <span class="caret">{{ item.hasBody ? (expanded(item) ? '−' : '+') : '' }}</span>
      </button>
      <div v-if="expanded(item)" class="body">
        <div v-if="item.key === 'style' && styleText" ref="preview" class="preview" @scroll="trackScroll">{{ styleText }}<i v-if="item.active" /></div>
        <p v-for="field in item.fields" :key="field.key">
          <b>{{ field.title }}</b>{{ field.value }}<i v-if="item.active && field.key === activeField" />
        </p>
        <GenerationLines v-if="item.active && !item.hasBody" />
      </div>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Check } from '@/components/icons'
import GenerationLines from '../generation/GenerationLines.vue'
type Field = { key: string; title: string; value: string }
const props = defineProps<{
  dimensions: Array<{ key: string; label: string; fields: Field[] }>
  activeDimension: string
  activeField: string
  completed: Set<string>
  styleText: string
  styleDone: boolean
}>()
const items = computed(() => [
  { key: 'style', label: '文风公约', fields: [], active: !props.styleDone,
    done: props.styleDone && Boolean(props.styleText), hasBody: Boolean(props.styleText) },
  ...props.dimensions.map(dim => ({
    ...dim, hasBody: dim.fields.length > 0, done: props.completed.has(dim.key),
    active: props.styleDone && dim.key === props.activeDimension && !props.completed.has(dim.key),
  })),
])
const overrides = ref<Record<string, boolean>>({})
function expanded(item: typeof items.value[number]) {
  // Do not remove earlier rows from the layout as the active dimension advances.
  return overrides.value[item.key] ?? (item.active || item.hasBody)
}
const preview = ref<HTMLElement[]>([])
let follow = true
function trackScroll(e: Event) {
  const el = e.target as HTMLElement
  follow = el.scrollHeight - el.clientHeight - el.scrollTop < 24
}
watch(() => props.styleText, () => {
  const el = preview.value[0]
  if (follow && el) el.scrollTop = el.scrollHeight
}, { flush: 'post' })
</script>

<style scoped>
.stages { display:grid; gap:8px; grid-template-columns:minmax(0,1fr) }
section { border:1px solid var(--app-border); border-radius:10px; background:var(--app-surface) }
.active { border-color:var(--color-brand-border); background:var(--app-surface-subtle) }
button { display:flex; width:100%; align-items:center; gap:10px; border:0; padding:12px 14px; background:none; font:inherit; color:var(--app-text-primary); cursor:pointer }
button:disabled { cursor:default }
strong { font-size:var(--font-size-label); font-weight:var(--font-weight-strong) }
small { margin-left:auto; color:var(--app-text-muted); font-size:var(--font-size-caption) }
.caret { width:12px; color:var(--app-text-muted) }
.dot { width:14px; height:14px; display:grid; place-items:center; border-radius:50%; box-shadow:inset 0 0 0 1px var(--app-border) }
.done { background:var(--color-success); color:white }
.done svg { width:11px; height:11px }
.active .dot { box-shadow:inset 0 0 0 4px var(--color-brand) }
.active small { color:var(--color-brand) }
.body { padding:0 18px 16px; font-size:var(--font-size-body); line-height:var(--line-height-reading); color:var(--app-text-secondary); overflow-wrap:anywhere; white-space:pre-wrap }
.preview { max-height:10em; overflow:auto; scrollbar-gutter:stable; overflow-anchor:none }
p { margin:8px 0 0 }
b { display:block; color:var(--app-text-primary); font-size:var(--font-size-label) }
i { display:inline-block; height:1em; width:2px; margin-left:3px; background:var(--color-brand); vertical-align:middle }
@media (prefers-reduced-motion:no-preference) { i { animation:blink 1s infinite alternate } }
@keyframes blink { to { opacity:.15 } }
@media (max-height:800px) {
  .stages { gap:6px }
  button { padding:8px 12px }
  .body { padding-bottom:10px }
}
</style>

<template>
  <section class="tools" :class="{ embedded, reading: reading && !defense }">
    <header class="pp-page-bar">
      <button class="pp-button back" @click="reading = false"><Back />模板列表</button>
      <router-link v-if="!embedded" class="pp-button home" to="/" aria-label="书架"><Back /><span>书架</span></router-link>
      <h1><Prompt />我的工具</h1>
      <div class="pp-options">
        <button class="pp-choice" :aria-pressed="!defense" @click="defense = false"><Library />提示词库</button>
        <button class="pp-choice" :aria-pressed="defense" @click="defense = true"><Shield />文风防护</button>
      </div>
      <div class="actions">
        <router-link v-if="!embedded" class="pp-button" to="/square"><World />社区工坊</router-link>
        <template v-if="!defense">
          <button class="pp-button" :disabled="loading || !loaded || editor?.busy" @click="transfer = true"><ArchiveBooks />导入与备份</button>
          <button class="pp-button primary" :disabled="loading || !loaded || editor?.busy" @click="choose(null)"><Plus />新建模板</button>
        </template>
        <button v-if="embedded" class="pp-link" aria-label="关闭我的工具" @click="$emit('close')"><Close /></button>
      </div>
    </header>
    <div v-show="defense" class="dashboard"><AntiAIDashboard v-if="visitedDefense" /></div>
    <div v-show="!defense" class="layout" :class="{ reading }">
      <nav aria-label="模板分类">
        <p>工具库</p>
        <button v-for="group in groups" :key="group.key" class="pp-nav" :aria-current="scope === group.key ? 'page' : undefined"
          @click="filter(group.key)"><component :is="group.icon" />{{ group.name }}<small>{{ group.items.length }}</small></button>
        <p>写作环节</p>
        <button v-for="cat in categories" :key="cat.key" class="pp-nav" :aria-current="scope === cat.key ? 'page' : undefined"
          @click="filter(cat.key)">{{ cat.name }}<small>{{ cat.items.length }}</small></button>
      </nav>
      <aside>
        <div class="find">
          <select v-model="scope" aria-label="模板分类">
            <option v-for="item in collections" :key="item.key" :value="item.key">{{ item.name }} · {{ item.items.length }}</option>
          </select>
          <label><Search /><input ref="search" v-model="query" type="search" aria-label="搜索提示词"
            aria-keyshortcuts="Control+K Meta+K" placeholder="搜索名称、变量或标签" @keydown.enter="openFirst" /></label>
          <button v-if="hasHiddenDraft" class="pp-button resume" @click="resumeDraft">
            <Pencil />返回未保存的草稿
          </button>
          <div class="count"><strong>{{ collection.name }}</strong><span aria-live="polite">{{ results.length }} 项</span></div>
        </div>
        <div ref="list" class="results">
          <div v-if="loading && !loaded" role="status" class="empty">正在读取本地模板…</div>
          <div v-else-if="error" class="empty" role="alert">{{ error }}<button class="pp-button" @click="load()">重试</button></div>
          <div v-else-if="!results.length" class="empty">
            {{ query ? '当前分类下没有匹配项' : scope === 'favorites' ? '点击模板旁的书签即可收藏' : '这里还没有模板' }}
            <button v-if="query && scope !== 'all'" class="pp-button" @click="filter('all')">在全部模板中搜索</button>
            <button class="pp-button" @click="reset">查看全部模板</button>
          </div>
          <NodeCard v-for="node in results" :key="node.id" :node="node" :category="categoryNames.get(node.category) || node.category"
            :selected="selected === node.node_key" :favorite="favorites.includes(node.node_key)"
            @select="choose(node.node_key)" @bookmark="bookmark(node.node_key)" />
        </div>
      </aside>
      <main>
        <PromptDetailPanel v-if="selected !== undefined" :key="revision + ':' + selected" ref="editor"
          :node-key="selected" :categories="categoryNames" @saved="saved" @synced="syncNode" @deleted="deleted" @cancel="cancelCreation" />
        <div v-else class="empty">{{ loading ? '正在打开工具库…' : '选择一份模板，或新建自己的提示词。' }}</div>
      </main>
    </div>
    <PromptTransfer v-if="transfer" :nodes="nodes" :dirty="!!editor?.dirty" @close="transfer = false" @changed="imported" />
  </section>
</template>

<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useMessage } from 'naive-ui'
import { ArchiveBooks, Back, Bookmark, Clock, Close, Library, Pencil, Plus, Prompt, Quill, Search, Shield, World } from '@/components/icons'
import { promptPlazaApi, type PromptNode } from '@/api/llmControl'
import { useEventListener } from '@vueuse/core'
import { useToolPreferences } from './promptPlaza/useToolPreferences'
import { usePromptPlazaBridge } from '@/stores/promptPlazaBridge'
import NodeCard from './promptPlaza/NodeCard.vue'
import PromptDetailPanel from './promptPlaza/PromptDetailPanel.vue'
import PromptTransfer from './promptPlaza/PromptTransfer.vue'
import { matches, searchIndex } from './promptPlaza/promptTools'
import { useToolGuard } from './promptPlaza/useToolGuard'

const AntiAIDashboard = defineAsyncComponent(() => import('./promptPlaza/AntiAIDashboard.vue'))
const props = defineProps<{ embedded?: boolean; initialKey?: string }>()
defineEmits<{ close: [] }>()
const route = useRoute()
const router = useRouter()
const message = useMessage()
const bridge = usePromptPlazaBridge()
const editor = ref<InstanceType<typeof PromptDetailPanel>>()
const list = ref<HTMLElement>()
const search = ref<HTMLInputElement>()
const previous = ref<string>()
const defense = ref(false)
const visitedDefense = ref(false)
watch(defense, active => { if (active) visitedDefense.value = true })
const transfer = ref(false)
const nodes = shallowRef<PromptNode[]>([])
const categoryNames = shallowRef(new Map<string, string>())
const scope = ref('all')
const query = ref('')
const loading = ref(false)
const loaded = ref(false)
const error = ref('')
const selected = ref<string | null>()
const reading = ref(false)
const revision = ref(0)
const { canLeave } = useToolGuard(() => !!editor.value?.dirty, () => !!editor.value?.busy)
defineExpose({ canLeave })

const { favorites, recent, bookmark, remember, forget } = useToolPreferences()

const byKey = computed(() => new Map(nodes.value.map(node => [node.node_key, node])))
const index = computed(() => new Map(nodes.value.map(node => [node.node_key, searchIndex(node)])))
function lookup(keys: string[]) { return keys.flatMap(key => byKey.value.get(key) ?? []) }
const groups = computed(() => [
  { key: 'all', name: '全部模板', icon: Library, items: nodes.value },
  { key: 'favorites', name: '我的收藏', icon: Bookmark, items: lookup(favorites.value) },
  { key: 'recent', name: '最近打开', icon: Clock, items: lookup(recent.value) },
  { key: 'mine', name: '我的创作', icon: Quill, items: nodes.value.filter(node => !node.is_builtin) },
  { key: 'edited', name: '已改内置', icon: Pencil, items: nodes.value.filter(node => node.is_builtin && node.has_user_edit) },
])
const categories = computed(() => Array.from(categoryNames.value, ([key, name]) => ({
  key: 'cat-' + key, name, items: nodes.value.filter(node => node.category === key),
})).filter(item => item.items.length))
const collections = computed(() => [...groups.value, ...categories.value])
const collection = computed(() => collections.value.find(item => item.key === scope.value) ?? groups.value[0])
const results = computed(() => collection.value.items.filter(node => matches(index.value.get(node.node_key) ?? '', query.value)))
function filter(key: string) {
  scope.value = key
  reading.value = false
}
function reset() { filter('all'); query.value = '' }

watch(selected, key => {
  if (!props.embedded && loaded.value && route.name === 'PromptTools' && (key || undefined) !== route.query.node) {
    void router.replace({ query: { ...route.query, node: key || undefined } })
  }
})

const inResults = computed(() => results.value.some(node => node.node_key === selected.value))
const hasHiddenDraft = computed(() => editor.value?.dirty && !inResults.value)

watch([scope, query], () => list.value?.scrollTo(0, 0))
// A filter can hide a draft. Reconcile again after the editor is reset or a write completes.
watch([results, () => editor.value?.dirty, () => editor.value?.busy], ([current, dirty, busy]) => {
  if (loading.value || dirty || busy || selected.value === null || inResults.value) return
  selected.value = current[0]?.node_key
  if (!selected.value) reading.value = false
})

function resumeDraft() {
  reset()
  reading.value = true
  void nextTick(() => list.value?.querySelector('.selected')?.scrollIntoView({ block: 'center' }))
}

function openFirst(event: KeyboardEvent) {
  if (!event.isComposing && results.value.length) void choose(results.value[0].node_key)
}

useEventListener(document, 'keydown', event => {
  if (event.defaultPrevented || event.isComposing || transfer.value || defense.value) return
  if (!(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== 'k') return
  event.preventDefault()
  reading.value = false
  void nextTick(() => search.value?.select())
})

async function choose(key?: string | null) {
  if (loading.value) return
  if (key !== selected.value && !(await canLeave())) return
  if (key === null && selected.value !== null) previous.value = selected.value
  selected.value = key
  reading.value = key !== undefined
  if (key) remember(key)
}

async function cancelCreation() {
  const target = results.value.find(item => item.node_key === previous.value) ?? results.value[0]
  await choose(target?.node_key)
}

async function load(preferred?: string) {
  loading.value = true
  error.value = ''
  try {
    const data = await promptPlazaApi.plazaInit()
    nodes.value = Object.values(data.nodes_by_category).flat()
    const labels = new Map(data.categories.map(cat => [cat.key, cat.name.replace(/^[^\p{L}\p{N}]+/u, '')]))
    if (!labels.has('chapter')) labels.set('chapter', '章节处理')
    for (const node of nodes.value) {
      if (!labels.has(node.category)) labels.set(node.category, node.category || '未分类')
    }
    categoryNames.value = labels
    loaded.value = true
    if (preferred && !byKey.value.has(preferred)) {
      message.warning('没有找到对应模板，可在库中搜索。')
      query.value = preferred
    }
    const target = preferred && byKey.value.has(preferred) ? preferred : results.value[0]?.node_key
    selected.value = target
    if (target && preferred) {
      if (!byKey.value.get(target)?.is_builtin) scope.value = 'mine'
      remember(target)
      reading.value = true
      await nextTick()
      list.value?.querySelector('.selected')?.scrollIntoView({ block: 'center' })
    }
  } catch {
    error.value = '无法读取本地工具库'
  } finally { loading.value = false }
}

function syncNode(node: PromptNode) {
  if (byKey.value.get(node.node_key)?.active_version_id === node.active_version_id) return
  nodes.value = nodes.value.map(item => item.node_key === node.node_key ? node : item)
}

function saved(node: PromptNode) {
  const fresh = !byKey.value.has(node.node_key)
  if (fresh) {
    reset()
    nodes.value = [node, ...nodes.value]
    scope.value = 'mine'
    if (!categoryNames.value.has(node.category)) categoryNames.value = new Map(categoryNames.value).set(node.category, node.category)
  } else {
    syncNode(node)
  }
  selected.value = node.node_key
  if (!inResults.value) reset()
  reading.value = true
  remember(node.node_key)
  bridge.notifyPromptSaved(node.node_key)
}

function deleted(key: string) {
  nodes.value = nodes.value.filter(item => item.node_key !== key)
  forget(key)
  selected.value = results.value[0]?.node_key
  reading.value = false
}

async function imported(keys: string[]) {
  for (const key of keys) bridge.notifyPromptSaved(key)
  selected.value = undefined
  revision.value++
  reset()
  await load(keys.length === 1 ? keys[0] : undefined)
}
onMounted(() => load(props.initialKey || (typeof route.query.node === 'string' ? route.query.node : undefined)))
</script>

<style scoped>
.tools { display: flex; flex-direction: column; height: 100dvh; background: var(--app-surface); color: var(--app-text-primary); font-size: var(--font-size-body); overflow: hidden }
.embedded { height: 100% }
.pp-page-bar h1 { margin: 0; white-space: nowrap }
.embedded h1 { border: none; padding: 0 }
.actions { margin-left: auto; display: flex; align-items: center; gap: 6px }
.layout { display: grid; grid-template-columns: 195px clamp(275px, 23%, 370px) minmax(0, 1fr); flex: 1; min-height: 0 }
nav, aside { border-right: 1px solid var(--app-border); min-height: 0; min-width: 0 }
nav { padding: 0 13px 20px; background: var(--app-surface-subtle); overflow: auto }
nav p { font-size: var(--font-size-caption); color: var(--app-text-secondary); font-weight: var(--font-weight-strong); margin: 24px 12px 8px }
.pp-nav { min-height: 38px; font-size: var(--font-size-label); gap: 8px }
.pp-nav svg { font-size: var(--font-size-section) }
small, .count span { margin-left: auto; font-size: var(--font-size-caption); font-variant-numeric: tabular-nums; color: var(--app-text-secondary) }
aside, main { display: flex; flex-direction: column; overflow: hidden }
.find { padding: 20px 17px 10px }
.find label, select { display: flex; align-items: center; padding: 0 10px; gap: 8px; border: 1px solid var(--app-border); background: var(--app-surface-subtle); color: var(--app-text-secondary); border-radius: 9px; height: 38px }
.find label:focus-within { border-color: var(--color-brand) }
input { background: transparent; border: none; font: inherit; color: var(--app-text-primary); min-width: 0; width: 100%; outline: none }
.count { display: flex; align-items: center; padding: 18px 4px 0; font-size: var(--font-size-label) }
.results, .dashboard { overflow: auto; overscroll-behavior: contain; padding: 0 10px 16px }
.dashboard { width: min(1120px, 100%); box-sizing: border-box; margin: 0 auto; padding: 16px }
.empty { margin: auto; padding: 30px 14px; text-align: center; color: var(--app-text-secondary) }
.empty button { display: flex; margin: 8px auto; color: var(--color-brand) }
select, .back { display: none }
.resume { margin-top: 9px; width: 100%; color: var(--pp-warm); font-size: var(--font-size-label); background: var(--app-surface-subtle) }
@media(max-height: 740px) {
  nav p { margin-top: 14px }
  .pp-nav { min-height: 35px }
}
@media(max-width: 1140px) {
  .layout { grid-template-columns: 265px minmax(0, 1fr) }
  nav { display: none }
  select { display: block; width: 100%; margin-bottom: 9px; font: inherit }
  .pp-page-bar { gap: 6px; padding: 10px }
}
@media(max-width: 820px) {
  .layout { display: flex; flex-direction: column }
  aside, main { flex: 1; min-height: 0 }
  .reading aside, .layout:not(.reading) main { display: none }
  .tools.reading .back { display: flex; padding-inline: 6px }
  .tools.reading :is(.home, h1, .actions .pp-button) { display: none }
  .tools.reading .actions { margin-left: auto }
  .resume { padding-inline: 6px }
  .actions { flex-wrap: wrap; margin-left: 0 }
  .pp-page-bar { max-height: 32dvh; overflow: auto }
}
@media(max-width: 580px) {
  .pp-page-bar { gap: 6px; padding: 7px 10px }
  .pp-page-bar h1 { font-size: var(--font-size-body); padding-left: 9px }
  .pp-page-bar .home span, .pp-page-bar .pp-choice svg { display: none }
  .pp-page-bar .home { padding-inline: 7px }
  .pp-options { margin-left: auto }
  .pp-choice { padding-inline: 8px }
  .actions { gap: 4px; margin-left: auto }
  .actions .pp-button { padding-inline: 8px; font-size: var(--font-size-label); gap: 5px; min-height: 34px }
  .tools.embedded.reading .actions { margin-left: 0 }
  .find { padding: 12px 14px 8px }
  .count { padding-top: 12px }
}
@media(max-width: 360px) {
  .pp-page-bar h1 svg, .actions .pp-button:not(.primary) svg { display: none }
  .pp-choice { padding-inline: 6px }
}
</style>

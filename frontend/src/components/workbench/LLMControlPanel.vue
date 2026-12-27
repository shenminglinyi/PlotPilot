<template>
  <div class="llm-panel">
    <div v-if="loading" class="state" role="status"><n-spin size="small" />正在读取模型配置…</div>
    <div v-else-if="loadError" class="state" role="alert">
      {{ loadError }} <n-button size="small" @click="load">重试</n-button>
    </div>
    <div v-else-if="saved && draft && current" class="layout">
      <section class="card editor">
        <header>
          <h3><n-icon><HardwareChipOutline /></n-icon>模型配置</h3>
          <div class="switcher" role="group" aria-label="模型使用方式">
            <button type="button" :aria-pressed="!independent" :disabled="busy" @click="setMode(false)">共用一个模型</button>
            <button type="button" :aria-pressed="independent" :disabled="busy" @click="setMode(true)">按任务设置</button>
          </div>
        </header>
        <nav v-if="independent" class="role-tabs" aria-label="选择任务">
          <button v-for="role in roles" :key="role.name" type="button"
            :aria-pressed="current.id === role.id" :disabled="busy" @click="select(role.id)">
            {{ role.name }}
          </button>
        </nav>
        <p class="hint">{{ hint }}</p>

        <div class="profile-head">
          <strong>{{ current.name || '未命名配置' }}</strong>
          <n-button size="small" text :disabled="busy" @click="addProfile(true)">
            <template #icon><n-icon><CopyOutline /></n-icon></template>复制
          </n-button>
          <n-popconfirm v-if="!task && !isMain" @positive-click="removeProfile">
            <template #trigger><n-button size="small" text type="error" :disabled="busy">删除</n-button></template>
            从草稿移除「{{ current.name }}」？保存后生效。
          </n-popconfirm>
        </div>

        <EndpointGrid :key="current.id" :model-value="current" :presets="saved.presets"
          :busy="busy" :task="task" :models="models" :can-fetch="hasKey"
          :fetching="action === 'fetch'" @fetch="fetchModels" />
        <div class="advanced" :inert="busy">
          <InferenceCollapse :key="current.id" v-model:temperature="current.temperature"
            v-model:max-tokens="current.max_tokens" v-model:timeout-seconds="current.timeout_seconds" />
          <details :key="'extras-' + current.id">
            <summary>档案名称、备注与高级参数</summary>
            <div class="extra-fields">
              <label v-if="!task">档案名称<n-input v-model:value="current.name" /></label>
              <label>备注<n-input v-model:value="current.notes" type="textarea" :autosize="{ minRows: 1, maxRows: 4 }" /></label>
              <label v-for="field in extraFields" :key="field">{{ field }} · JSON
                <n-input v-model:value="current.json[field]" type="textarea" :autosize="{ minRows: 2, maxRows: 8 }" />
              </label>
            </div>
          </details>
        </div>

        <div class="actions">
          <n-alert v-if="feedback" :type="feedback.type" :show-icon="false" role="status">{{ feedback.text }}</n-alert>
          <footer>
            <n-button :loading="action === 'test'" :disabled="busy || !hasKey || !current.model.trim()" @click="test">
              <template #icon><n-icon><PulseOutline /></n-icon></template>测试连接
            </n-button>
            <span class="spacer" />
            <n-button v-if="dirty" text :disabled="busy" @click="restore">撤销更改</n-button>
            <n-button v-if="!isMain && !task" secondary :disabled="busy || !dirty" @click="save(false)">仅保存</n-button>
            <n-button type="primary" :loading="action === 'save'"
              :disabled="busy || (!dirty && (isMain || task))" @click="save(!isMain && !task)">
              {{ !isMain && !task ? '保存并启用' : independent ? '保存全部配置' : '保存配置' }}
            </n-button>
          </footer>
        </div>
      </section>

      <aside>
        <section class="card active-model">
          <header>
            <h3><n-icon><LayersOutline /></n-icon>当前模型</h3>
            <n-button text size="small" :disabled="busy || dirty" @click="load">
              <template #icon><n-icon><RefreshOutline /></n-icon></template>刷新
            </n-button>
          </header>
          <p v-if="saved.runtime.using_mock" class="hint">填好 API Key 和模型 ID，测试后保存即可使用。</p>
          <template v-else>
            <strong>{{ saved.runtime.model }}</strong>
            <p>{{ savedPreset }} · {{ apiLabel(saved.runtime.api_id || saved.runtime.protocol || '') }}</p>
          </template>
          <div class="meta">
            {{ saved.config.endpoint_mode === 'independent' ? '按任务设置' : '共用一个模型' }}
            <span v-if="dirty">有未保存的更改</span>
          </div>
        </section>
        <section class="card profiles">
          <header>
            <h3>配置档案</h3>
            <n-button text type="primary" size="small" :disabled="busy" @click="addProfile(false)">
              <template #icon><n-icon><AddOutline /></n-icon></template>新增
            </n-button>
          </header>
          <div class="profile-list">
            <button v-for="p in alternatives" :key="p.id" type="button" class="profile"
              :aria-pressed="current.id === p.id" :disabled="busy" @click="select(p.id)">
              <span>
                <strong>{{ p.name || '未命名配置' }}</strong>
                <small v-if="p.id === saved.config.active_profile_id">主力</small>
                <small v-else-if="!saved.config.profiles.some(item => item.id === p.id)">草稿</small>
              </span>
              <span>{{ p.model || '未填写模型 ID' }}</span>
            </button>
          </div>
        </section>
        <p class="local-note"><n-icon><LockClosedOutline /></n-icon>配置保存在本机。测试连接不会切换当前模型。</p>
      </aside>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useMessage } from 'naive-ui'
import {
  Plus as AddOutline,
  Copy as CopyOutline,
  Processor as HardwareChipOutline,
  Layers as LayersOutline,
  Padlock as LockClosedOutline,
  Activity as PulseOutline,
  Refresh as RefreshOutline,
} from '@/components/icons'
import { llmControlApi, type LLMControlPanelData, type ModelItem } from '@/api/llmControl'
import { formatApiError } from '@/utils/apiError'
import EndpointGrid from '../settings/sections/EngineMatrixEndpointGrid.vue'
import InferenceCollapse from '../settings/sections/EngineMatrixInferenceCollapse.vue'
import {
  apiLabel, createProfile, extraFields, matchPreset, taskNames, toDraft, toProfile,
  type DraftConfig, type ProfileDraft,
} from './llmProfiles'
import { isLocalGateway } from './llmProfiles'

const message = useMessage()
const saved = ref<LLMControlPanelData>()
const draft = ref<DraftConfig>()
const initial = ref('')
const selectedId = ref('')
const loading = ref(false)
const loadError = ref('')
const action = ref<'fetch' | 'test' | 'save' | ''>('')
const busy = computed(() => Boolean(action.value))
const feedback = ref<{ type: 'success' | 'warning' | 'error', text: string }>()
const models = ref<ModelItem[]>([])
const independent = computed(() => draft.value?.endpoint_mode === 'independent')
const dirty = computed(() => JSON.stringify(draft.value) !== initial.value)
const main = computed(() => draft.value?.profiles.find(p => p.id === draft.value?.active_profile_id))
const current = computed(() => draft.value?.profiles.find(p => p.id === selectedId.value))
const isMain = computed(() => current.value?.id === main.value?.id)
const taskIds = ref<string[]>([])
const task = computed(() => taskIds.value.includes(selectedId.value))
const hasKey = computed(() => {
  const profile = current.value
  const primary = main.value
  if (!profile || !primary) return false
  if (profile.api_key.trim() || (profile.protocol === 'openai' && isLocalGateway(profile.base_url))) return true
  return task.value && primary.protocol === profile.protocol && Boolean(primary.api_key.trim())
    && (!profile.base_url.trim() || profile.base_url.trim() === primary.base_url.trim())
})
const alternatives = computed(() => draft.value?.profiles.filter(p => !taskIds.value.includes(p.id)) ?? [])
const savedPreset = computed(() => {
  const data = saved.value
  const profile = data?.config.profiles.find(p => p.id === data.config.active_profile_id)
  return profile && data ? matchPreset(profile, data.presets)?.label || '自定义网关' : ''
})
const roles = computed(() => [
  { name: '主力模型', id: main.value?.id ?? '' },
  ...taskNames.map((name, i) => ({ name, id: taskIds.value[i] ?? '' })),
])
const hint = computed(() => {
  if (task.value) return current.value?.name === '经济模型'
    ? '用于批量处理等轻量任务。模型 ID 留空时使用主力模型。'
    : '用于知识图谱抽取。模型 ID 留空时使用主力模型。'
  if (!isMain.value) return '正在编辑备用档案。保存并启用后，它将成为主力模型。'
  return independent.value ? '主力模型负责写作、分析与规划。' : '写作、分析、规划和知识抽取都使用这个模型。'
})

function syncRoles(config: DraftConfig) {
  const primary = config.profiles.find(p => p.id === config.active_profile_id)
  taskIds.value = taskNames.map((name, index) => {
    const existing = config.profiles.find(p => p !== primary && p.name === name)
    if (existing) return existing.id
    if (config.endpoint_mode !== 'independent') return ''
    const role = createProfile(name, primary?.protocol)
    role.temperature = index === 0 ? 0.5 : 0.3
    config.profiles.push(role)
    return role.id
  })
}

function restore() {
  const data = saved.value
  if (!data) return
  const config = { ...data.config, profiles: data.config.profiles.map(toDraft) }
  syncRoles(config)
  draft.value = config
  initial.value = JSON.stringify(config)
  select(config.active_profile_id || config.profiles[0]?.id || '')
}

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const data = await llmControlApi.getPanel()
    if (!data?.config?.profiles?.length) throw new Error('未读到模型档案，请重新加载')
    saved.value = data
    restore()
  } catch (error) {
    loadError.value = formatApiError(error, '读取模型配置失败')
  } finally {
    loading.value = false
  }
}

function setMode(byTask: boolean) {
  if (!draft.value) return
  draft.value.endpoint_mode = byTask ? 'independent' : 'unified'
  if (byTask) syncRoles(draft.value)
  select(main.value?.id ?? '')
}

function select(id: string) {
  selectedId.value = id
  models.value = []
  feedback.value = undefined
}

function addProfile(copy: boolean) {
  if (!draft.value || !current.value) return
  const next = createProfile('新配置')
  if (copy) {
    const source = current.value
    Object.assign(next, source, { id: next.id, name: source.name + ' 副本', json: { ...source.json } })
  }
  const base = next.name
  let count = 2
  while (draft.value.profiles.some(p => p.name === next.name)) next.name = base + ' ' + count++
  draft.value.profiles.push(next)
  select(next.id)
}

function removeProfile() {
  if (!draft.value || isMain.value || task.value) return
  draft.value.profiles = draft.value.profiles.filter(p => p.id !== selectedId.value)
  select(main.value?.id || '')
}

function payload(profile: ProfileDraft) {
  const result = toProfile(profile)
  if (task.value && main.value) return { ...result, main_profile: toProfile(main.value) }
  return result
}

async function fetchModels() {
  if (!current.value || busy.value) return
  action.value = 'fetch'
  models.value = []
  feedback.value = undefined
  try {
    const result = await llmControlApi.fetchModels(payload(current.value))
    models.value = result.items
    if (!models.value.length) feedback.value = { type: 'warning', text: '列表为空，可手动填写模型 ID 后测试连接。' }
  } catch (error) {
    feedback.value = { type: 'warning', text: formatApiError(error, '获取列表失败，可手动填写模型 ID。') }
  } finally {
    action.value = ''
  }
}

async function test() {
  if (!current.value || busy.value) return
  action.value = 'test'
  feedback.value = undefined
  try {
    const result = await llmControlApi.testProfile(payload(current.value))
    const info = [apiLabel(result.api_id), result.latency_ms + ' ms'].filter(Boolean).join(' · ')
    feedback.value = result.ok
      ? { type: 'success', text: '流式连接成功 · ' + info }
      : { type: 'error', text: info + ' · ' + (result.error || '连接失败') }
  } catch (error) {
    feedback.value = { type: 'error', text: formatApiError(error, '测试连接失败') }
  } finally {
    action.value = ''
  }
}

async function save(activate: boolean) {
  const config = draft.value
  if (!config || !current.value || busy.value) return
  action.value = 'save'
  feedback.value = undefined
  try {
    const profiles = config.profiles.map(toProfile)
    if (profiles.some(p => !taskIds.value.includes(p.id) && taskNames.includes(p.name)
      && !saved.value?.config.profiles.some(existing => existing.id === p.id && existing.name === p.name))) {
      throw new Error('经济模型和知识图谱模型是任务专用名称，请修改档案名称')
    }
    const activeId = activate ? current.value.id : config.active_profile_id
    const active = profiles.find(p => p.id === activeId)
    if (activate && (!active?.model || (!active.api_key && !(active.protocol === 'openai' && isLocalGateway(active.base_url))))) throw new Error('启用前请填写 API Key 和模型 ID')
    const previous = selectedId.value
    saved.value = await llmControlApi.saveConfig({ ...config, active_profile_id: activeId, profiles })
    restore()
    if (draft.value?.profiles.some(p => p.id === previous)) select(previous)
    message.success(activate ? '已保存并切换主力模型' : '配置已保存')
  } catch (error) {
    feedback.value = { type: 'error', text: formatApiError(error, '保存失败，草稿已保留') }
  } finally {
    action.value = ''
  }
}

watch(current, () => { feedback.value = undefined }, { deep: true })
watch(() => [current.value?.protocol, current.value?.base_url, current.value?.api_key], () => { models.value = [] })
onMounted(load)
</script>

<style scoped>
.llm-panel {
  container: llm / inline-size;
  color: var(--app-text-primary);
  font-size: var(--font-size-body);
  line-height: var(--line-height-ui);
}
.layout { display: grid; grid-template-columns: minmax(0, 1.95fr) minmax(245px, 1fr); gap: 16px; align-items: start }
.state { display: flex; align-items: center; justify-content: center; gap: 12px; padding: 48px 8px }
.card {
  min-width: 0;
  background: var(--app-surface);
  border: 1px solid var(--app-border-strong);
  border-radius: 14px;
  padding: 16px;
}
header, footer, h3, .profile-head, .switcher, .role-tabs, .meta, .local-note {
  display: flex;
  gap: 8px;
  align-items: center;
}
header, footer, .meta { justify-content: space-between; flex-wrap: wrap }
h3 { margin: 0; font-size: var(--font-size-section); font-weight: var(--font-weight-strong) }
h3 .n-icon { color: var(--color-brand); font-size: var(--font-size-heading) }
button { font: inherit; cursor: pointer; color: inherit; background: none; border: none }
button:disabled { cursor: default }
.switcher {
  background: var(--app-surface-subtle);
  border-radius: 8px;
  padding: 3px;
  border: 1px solid var(--app-border);
  gap: 2px;
}
.switcher button, .role-tabs button {
  font-size: var(--font-size-label);
  color: var(--app-text-muted);
  border-radius: 6px;
  padding: 5px 10px;
}
.switcher button[aria-pressed="true"] {
  background: var(--app-surface);
  box-shadow: 0 1px 4px var(--app-border-strong);
  color: var(--color-brand);
  font-weight: var(--font-weight-strong);
}
.role-tabs { margin-top: 14px; gap: 4px; flex-wrap: wrap }
.role-tabs button[aria-pressed="true"] { background: var(--color-brand-light); color: var(--color-brand); font-weight: var(--font-weight-strong) }
.hint, aside p, .meta, .local-note { margin: 8px 0 0; font-size: var(--font-size-caption); color: var(--app-text-muted); overflow-wrap: anywhere }
.profile-head { margin: 10px 0; padding-top: 10px; border-top: 1px solid var(--app-border); gap: 12px }
.profile-head strong { margin-right: auto; overflow-wrap: anywhere }
.advanced { margin: 12px 0; display: grid; gap: 8px }
.advanced details { background: var(--app-surface-subtle); border-radius: 8px; border: 1px solid var(--app-border) }
.advanced summary { cursor: pointer; padding: 9px 12px; font-size: var(--font-size-label); color: var(--app-text-secondary) }
.extra-fields { padding: 0 12px 12px; display: grid; gap: 10px }
.extra-fields label { font-size: var(--font-size-label); display: grid; gap: 4px }
.actions {
  position: sticky;
  bottom: -1px;
  z-index: 2;
  padding: 12px 0 4px;
  border-top: 1px solid var(--app-border);
  background: var(--app-surface);
}
.actions .n-alert { margin-bottom: 12px; max-height: 105px; overflow-y: auto }
footer { gap: 12px }
.spacer { flex: 1 }
.n-alert { overflow-wrap: anywhere }
aside { display: grid; gap: 14px; min-width: 0 }
.active-model {
  border-color: var(--color-brand-border);
  background: linear-gradient(120deg, var(--color-brand-light), transparent), var(--app-surface);
}
.active-model > strong { display: block; font-size: var(--font-size-title); overflow-wrap: anywhere; color: var(--color-brand); margin-top: 16px }
.active-model p { margin-top: 4px }
.meta { border-top: 1px solid var(--color-brand-border); margin-top: 14px; padding-top: 10px }
.meta span { color: var(--color-brand) }
.profiles header { margin-bottom: 12px }
.profile-list { display: grid; gap: 6px; max-height: 410px; overflow-y: auto }
.profile {
  display: grid;
  gap: 4px;
  text-align: left;
  padding: 10px 12px;
  border-radius: 9px;
  border: 1px solid transparent;
  background: var(--app-surface-subtle);
  min-width: 0;
  overflow-wrap: anywhere;
}
.profile:hover { border-color: var(--color-brand-border) }
.profile[aria-pressed="true"] { background: var(--color-brand-light); border-color: var(--color-brand) }
.profile span:first-child { display: flex; justify-content: space-between; align-items: center; gap: 8px }
.profile strong { font-size: var(--font-size-label) }
.profile small { color: var(--color-brand); font-size: var(--font-size-caption); flex-shrink: 0 }
.profile span:last-child { font-size: var(--font-size-caption); color: var(--app-text-muted) }
.local-note { align-items: flex-start; margin: 0 4px; gap: 6px }
.local-note .n-icon { margin-top: 2px }
@container llm (max-width: 755px) {
  .layout { grid-template-columns: minmax(0, 1fr) }
  .card { padding: 14px }
  .profile-list { grid-template-columns: repeat(auto-fit, minmax(min(200px, 100%), 1fr)) }
}
@container llm (max-width: 480px) {
  .spacer { display: none }
  footer { gap: 10px }
}
</style>

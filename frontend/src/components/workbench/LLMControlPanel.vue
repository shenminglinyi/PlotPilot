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

        <!-- 按任务设置 · 主配置视图（统一接入点 + 分任务选模型） -->
        <template v-if="isPrimaryTaskView && main">
          <div class="profile-head">
            <strong>{{ main.name || '未命名配置' }}</strong>
            <n-button size="small" text :disabled="busy" @click="addProfile(true)">
              <template #icon><n-icon><CopyOutline /></n-icon></template>复制
            </n-button>
          </div>

          <section class="gateway-section" aria-label="统一接口网关">
            <div class="section-bar">
              <div>
                <h4>统一接口网关</h4>
                <p class="hint">填写一次接入地址与密钥，获取模型列表后即可在下方为各任务分别选用模型。</p>
              </div>
              <n-button
                size="small"
                secondary
                type="primary"
                :disabled="busy || !canFetchMain"
                :loading="busyTarget === 'gateway-fetch'"
                @click="fetchMainModels"
              >
                <template #icon><n-icon><RefreshOutline /></n-icon></template>
                获取模型列表
              </n-button>
            </div>

            <EndpointGrid
              :key="'gateway-' + main.id"
              :model-value="main"
              :presets="saved.presets"
              :busy="busy"
              :task="false"
              :models="sharedModels"
              :can-fetch="canFetchMain"
              :fetching="busyTarget === 'gateway-fetch'"
              :hide-model="true"
              @fetch="fetchMainModels"
            />

            <p v-if="sharedModels.length" class="fetched-note">
              已加载 {{ sharedModels.length }} 个可选模型，可在下方下拉框随时切换；点击「获取模型列表」可刷新上游最新列表。
            </p>
            <n-alert v-if="gatewayFeedback" class="gateway-alert" :type="gatewayFeedback.type" :show-icon="false" role="status">
              {{ gatewayFeedback.text }}
            </n-alert>
          </section>

          <section class="roles-section" aria-label="按任务分配模型">
            <div class="section-bar">
              <div>
                <h4>按任务分配模型</h4>
                <p class="hint">经济模型与知识图谱模型默认沿用主力接口，也可单独开启独立接口。</p>
              </div>
            </div>

            <div class="role-cards">
              <TaskRoleCard
                ref="mainRoleCardRef"
                :key="main.id"
                :model-value="main"
                title="主力模型"
                description="写作、分析与规划"
                :is-main-role="true"
                :custom-endpoint="false"
                :presets="saved.presets"
                :models="sharedModels"
                :model-placeholder="mainPreset?.default_model || '选择或输入模型 ID'"
                :busy="busy"
                :can-connect="canFetchMain"
                :testing="busyTarget === 'test:' + main.id"
                :fetching="busyTarget === 'gateway-fetch'"
                :feedback="roleFeedback[main.id]"
                @test="testRole(main, false)"
              />

              <TaskRoleCard
                v-for="role in taskRoles"
                :ref="el => setTaskCardRef(role.profile.id, el)"
                :key="role.profile.id"
                :model-value="role.profile"
                :title="role.profile.name"
                :description="role.description"
                :is-main-role="false"
                :custom-endpoint="Boolean(customEndpoints[role.profile.id])"
                :presets="saved.presets"
                :models="customEndpoints[role.profile.id] ? (roleModels[role.profile.id] ?? []) : sharedModels"
                model-placeholder="留空时该任务使用主力模型"
                :busy="busy"
                :can-connect="canConnectRole(role.profile)"
                :testing="busyTarget === 'test:' + role.profile.id"
                :fetching="customEndpoints[role.profile.id] ? busyTarget === 'fetch:' + role.profile.id : busyTarget === 'gateway-fetch'"
                :feedback="roleFeedback[role.profile.id]"
                @update:custom-endpoint="toggleCustomEndpoint(role.profile.id, $event)"
                @fetch="fetchRoleModels(role.profile)"
                @test="testRole(role.profile, true)"
              />
            </div>
          </section>

          <div class="actions">
            <n-alert v-if="feedback" :type="feedback.type" :show-icon="false" role="status">{{ feedback.text }}</n-alert>
            <footer>
              <span class="spacer" />
              <n-button v-if="dirty" text :disabled="busy" @click="restore()">撤销更改</n-button>
              <n-button type="primary" :loading="busyTarget === 'save'" :disabled="busy || !dirty" @click="save(false)">
                保存全部配置
              </n-button>
            </footer>
          </div>
        </template>

        <!-- 共用一个模型 / 备用档案编辑视图 -->
        <template v-else>
          <p class="hint">{{ hint }}</p>

          <div class="profile-head">
            <strong>{{ current.name || '未命名配置' }}</strong>
            <n-button v-if="independent && !isMain && main" size="small" text type="primary" :disabled="busy" @click="select(main.id)">
              返回任务配置
            </n-button>
            <n-button size="small" text :disabled="busy" @click="addProfile(true)">
              <template #icon><n-icon><CopyOutline /></n-icon></template>复制
            </n-button>
            <n-popconfirm v-if="!task && !isMain" @positive-click="removeProfile">
              <template #trigger><n-button size="small" text type="error" :disabled="busy">删除</n-button></template>
              从草稿移除「{{ current.name }}」？保存后生效。
            </n-popconfirm>
          </div>

          <EndpointGrid ref="singleEndpointGridRef" :key="current.id" :model-value="current" :presets="saved.presets"
            :busy="busy" :task="task" :models="singleModels" :can-fetch="hasKey"
            :fetching="busyTarget === 'fetch:' + current.id" @fetch="fetchSingleModels" />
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
              <n-button :loading="busyTarget === 'test:' + current.id" :disabled="busy || !hasKey || !current.model.trim()" @click="testSingle">
                <template #icon><n-icon><PulseOutline /></n-icon></template>测试连接
              </n-button>
              <span class="spacer" />
              <n-button v-if="dirty" text :disabled="busy" @click="restore()">撤销更改</n-button>
              <n-button v-if="!isMain && !task" secondary :disabled="busy || !dirty" @click="save(false)">仅保存</n-button>
              <n-button type="primary" :loading="busyTarget === 'save'"
                :disabled="busy || (!dirty && (isMain || task))" @click="save(!isMain && !task)">
                {{ !isMain && !task ? '保存并启用' : '保存配置' }}
              </n-button>
            </footer>
          </div>
        </template>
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
import TaskRoleCard, { type RoleFeedback } from './TaskRoleCard.vue'
import {
  apiLabel,
  canConnectProfile,
  createProfile,
  prepareProfiles,
  extraFields,
  gatewayCacheKey,
  hasCustomEndpoint,
  hasOwnCredentials,
  matchPreset,
  normalizeSharedTaskProfile,
  readCachedModels,
  taskNames,
  toDraft,
  toProfile,
  writeCachedModels,
  type DraftConfig,
  type ProfileDraft,
} from './llmProfiles'

const taskDescriptions: Record<string, string> = {
  经济模型: '批量处理等轻量任务，留空沿用主力',
  知识图谱模型: '知识图谱抽取，留空沿用主力',
}

const message = useMessage()
const saved = ref<LLMControlPanelData>()
const draft = ref<DraftConfig>()
const initial = ref('')
const selectedId = ref('')
const loading = ref(false)
const loadError = ref('')
const busyTarget = ref('')
const busy = computed(() => Boolean(busyTarget.value))
const feedback = ref<RoleFeedback>()
const gatewayFeedback = ref<RoleFeedback>()
const roleFeedback = ref<Record<string, RoleFeedback | undefined>>({})
const singleModels = ref<ModelItem[]>([])
const sharedModels = ref<ModelItem[]>([])
const roleModels = ref<Record<string, ModelItem[]>>({})
const customEndpoints = ref<Record<string, boolean>>({})
const mainRoleCardRef = ref<InstanceType<typeof TaskRoleCard> | null>(null)
const singleEndpointGridRef = ref<InstanceType<typeof EndpointGrid> | null>(null)
const taskCardRefs: Record<string, InstanceType<typeof TaskRoleCard> | null> = {}

function setTaskCardRef(id: string, el: unknown) {
  taskCardRefs[id] = el as InstanceType<typeof TaskRoleCard> | null
}

function cacheKeyFor(profile: ProfileDraft | undefined, isTaskRole = false): string {
  const presets = saved.value?.presets ?? []
  const direct = gatewayCacheKey(profile, presets)
  if (direct) return direct
  if (isTaskRole && profile && main.value && profile.protocol === main.value.protocol) {
    return gatewayCacheKey(main.value, presets)
  }
  return ''
}

function loadCachedFor(profile: ProfileDraft | undefined, isTaskRole = false): ModelItem[] {
  return readCachedModels(cacheKeyFor(profile, isTaskRole))
}

const independent = computed(() => draft.value?.endpoint_mode === 'independent')
const snapshot = () => JSON.stringify([draft.value, customEndpoints.value])
const dirty = computed(() => snapshot() !== initial.value)
const main = computed(() => draft.value?.profiles.find(p => p.id === draft.value?.active_profile_id))
const current = computed(() => draft.value?.profiles.find(p => p.id === selectedId.value))
const isMain = computed(() => Boolean(current.value && main.value && current.value.id === main.value.id))
const taskIds = ref<string[]>([])
const task = computed(() => taskIds.value.includes(selectedId.value))
const isPrimaryTaskView = computed(() => independent.value && isMain.value)

const hasKey = computed(() => canConnectProfile(current.value, main.value, task.value))
const canFetchMain = computed(() => canConnectProfile(main.value, main.value, false))
const mainPreset = computed(() => (main.value && saved.value ? matchPreset(main.value, saved.value.presets) : undefined))

const taskRoles = computed(() => {
  const profiles = draft.value?.profiles ?? []
  return taskNames
    .map((name, index) => {
      const id = taskIds.value[index]
      const profile = profiles.find(p => p.id === id)
      if (!profile) return null
      return {
        profile,
        description: taskDescriptions[name] ?? '留空沿用主力',
      }
    })
    .filter((item): item is { profile: ProfileDraft; description: string } => item !== null)
})

const alternatives = computed(() => draft.value?.profiles.filter(p => !taskIds.value.includes(p.id)) ?? [])
const savedPreset = computed(() => {
  const data = saved.value
  const profile = data?.config.profiles.find(p => p.id === data.config.active_profile_id)
  return profile && data ? matchPreset(profile, data.presets)?.label || '自定义网关' : ''
})
const hint = computed(() => {
  if (!isMain.value) return '正在编辑备用档案。保存并启用后，它将成为主力模型。'
  return '写作、分析、规划和知识抽取都使用这个模型。'
})

function canConnectRole(role: ProfileDraft): boolean {
  if (customEndpoints.value[role.id]) {
    return canConnectProfile(role, main.value, true)
  }
  return canConnectProfile(main.value, main.value, false)
}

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

function initCustomEndpoints(config: DraftConfig, preserve = false) {
  const primary = config.profiles.find(p => p.id === config.active_profile_id)
  const next: Record<string, boolean> = {}
  for (const id of taskIds.value) {
    if (!id) continue
    const role = config.profiles.find(p => p.id === id)
    next[id] = preserve && id in customEndpoints.value
      ? customEndpoints.value[id]!
      : Boolean(role && hasCustomEndpoint(role, primary))
  }
  customEndpoints.value = next
}

function restore(preserveSharedModels = false) {
  const data = saved.value
  if (!data) return
  const prevMain = main.value
  const prevShared = sharedModels.value
  const config: DraftConfig = { ...data.config, profiles: data.config.profiles.map(toDraft) }
  syncRoles(config)
  initCustomEndpoints(config)
  draft.value = config
  initial.value = snapshot()
  const nextMain = config.profiles.find(p => p.id === config.active_profile_id)
  const sameMainGateway = preserveSharedModels && prevMain && nextMain
    && prevMain.protocol === nextMain.protocol
    && prevMain.base_url === nextMain.base_url
    && prevMain.api_key === nextMain.api_key
  sharedModels.value = sameMainGateway && prevShared.length
    ? prevShared
    : readCachedModels(gatewayCacheKey(nextMain, data.presets))
  const nextRoleModels: Record<string, ModelItem[]> = {}
  for (const id of taskIds.value) {
    if (!id) continue
    const role = config.profiles.find(p => p.id === id)
    if (role && customEndpoints.value[id]) {
      const key = gatewayCacheKey(role, data.presets)
        || (nextMain && role.protocol === nextMain.protocol ? gatewayCacheKey(nextMain, data.presets) : '')
      nextRoleModels[id] = readCachedModels(key)
    }
  }
  roleModels.value = nextRoleModels
  roleFeedback.value = {}
  gatewayFeedback.value = undefined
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
  const wasMain = isMain.value
  const carryModels = wasMain ? (byTask ? singleModels.value : sharedModels.value) : []
  draft.value.endpoint_mode = byTask ? 'independent' : 'unified'
  if (byTask) {
    syncRoles(draft.value)
    initCustomEndpoints(draft.value, true)
  }
  select(main.value?.id ?? '')
  if (byTask) sharedModels.value = carryModels.length ? carryModels : loadCachedFor(main.value)
  else singleModels.value = carryModels.length ? carryModels : loadCachedFor(main.value)
}

function select(id: string) {
  selectedId.value = id
  const selected = draft.value?.profiles.find(p => p.id === id)
  singleModels.value = loadCachedFor(selected, taskIds.value.includes(id))
  feedback.value = undefined
}

function toggleCustomEndpoint(roleId: string, enabled: boolean) {
  const role = draft.value?.profiles.find(p => p.id === roleId)
  if (enabled && role && !hasCustomEndpoint(role, undefined) && main.value) {
    role.protocol = main.value.protocol
  }
  customEndpoints.value[roleId] = enabled
  roleModels.value[roleId] = enabled ? loadCachedFor(role, true) : []
  roleFeedback.value[roleId] = undefined
  // Keep the independent draft intact until save so the switch is reversible.
}

function addProfile(copy: boolean) {
  if (!draft.value || !current.value) return
  const source = isPrimaryTaskView.value && main.value ? main.value : current.value
  const next = createProfile('新配置')
  if (copy) {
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

function buildPayload(profile: ProfileDraft, isTaskRole: boolean) {
  const converted = toProfile(profile)
  if (!isTaskRole || !main.value) return converted
  const primary = toProfile(main.value)
  const effectiveRole = customEndpoints.value[profile.id]
    ? converted
    : normalizeSharedTaskProfile(converted, primary)
  return { ...effectiveRole, main_profile: primary }
}

async function fetchSingleModels() {
  if (!current.value || busy.value) return
  const target = current.value
  const isTaskRole = task.value
  busyTarget.value = 'fetch:' + target.id
  feedback.value = undefined
  let fetched = false
  try {
    const result = await llmControlApi.fetchModels(buildPayload(target, isTaskRole))
    singleModels.value = result.items
    if (result.items.length) {
      writeCachedModels(cacheKeyFor(target, isTaskRole), result.items)
      fetched = true
    } else {
      feedback.value = { type: 'warning', text: '列表为空，可手动填写模型 ID 后测试连接。' }
    }
  } catch (error) {
    feedback.value = { type: 'warning', text: formatApiError(error, '获取列表失败，可手动填写模型 ID。') }
  } finally {
    busyTarget.value = ''
  }
  if (fetched) await singleEndpointGridRef.value?.openModelList()
}

async function fetchMainModels() {
  if (!main.value || busy.value) return
  const target = main.value
  busyTarget.value = 'gateway-fetch'
  gatewayFeedback.value = undefined
  let fetched = false
  try {
    const result = await llmControlApi.fetchModels(toProfile(target))
    sharedModels.value = result.items
    if (result.items.length) {
      writeCachedModels(cacheKeyFor(target), result.items)
      fetched = true
    } else {
      gatewayFeedback.value = { type: 'warning', text: '列表为空，可手动填写模型 ID 后测试连接。' }
    }
  } catch (error) {
    gatewayFeedback.value = { type: 'warning', text: formatApiError(error, '获取列表失败，可手动填写模型 ID。') }
  } finally {
    busyTarget.value = ''
  }
  if (fetched) await mainRoleCardRef.value?.openModelList()
}

async function fetchRoleModels(role: ProfileDraft) {
  if (busy.value) return
  busyTarget.value = 'fetch:' + role.id
  roleFeedback.value[role.id] = undefined
  let fetched = false
  try {
    const result = await llmControlApi.fetchModels(buildPayload(role, true))
    roleModels.value[role.id] = result.items
    if (result.items.length) {
      writeCachedModels(cacheKeyFor(role, true), result.items)
      fetched = true
    } else {
      roleFeedback.value[role.id] = { type: 'warning', text: '列表为空，可手动填写模型 ID 后测试连接。' }
    }
  } catch (error) {
    roleFeedback.value[role.id] = { type: 'warning', text: formatApiError(error, '获取列表失败，可手动填写模型 ID。') }
  } finally {
    busyTarget.value = ''
  }
  if (fetched) await taskCardRefs[role.id]?.openModelList()
}

async function runConnectionTest(profile: ProfileDraft, isTaskRole: boolean): Promise<RoleFeedback> {
  const result = await llmControlApi.testProfile(buildPayload(profile, isTaskRole))
  const info = [apiLabel(result.api_id), result.latency_ms + ' ms'].filter(Boolean).join(' · ')
  return result.ok
    ? { type: 'success', text: '流式连接成功 · ' + info }
    : { type: 'error', text: info + ' · ' + (result.error || '连接失败') }
}

async function testSingle() {
  if (!current.value || busy.value) return
  busyTarget.value = 'test:' + current.value.id
  feedback.value = undefined
  try {
    feedback.value = await runConnectionTest(current.value, task.value)
  } catch (error) {
    feedback.value = { type: 'error', text: formatApiError(error, '测试连接失败') }
  } finally {
    busyTarget.value = ''
  }
}

async function testRole(role: ProfileDraft, isTaskRole: boolean) {
  if (busy.value) return
  busyTarget.value = 'test:' + role.id
  roleFeedback.value[role.id] = undefined
  try {
    roleFeedback.value[role.id] = await runConnectionTest(role, isTaskRole)
  } catch (error) {
    roleFeedback.value[role.id] = { type: 'error', text: formatApiError(error, '测试连接失败') }
  } finally {
    busyTarget.value = ''
  }
}

async function save(activate: boolean) {
  const config = draft.value
  if (!config || !current.value || busy.value) return
  busyTarget.value = 'save'
  feedback.value = undefined
  try {
    const activeId = activate ? current.value.id : config.active_profile_id
    const profiles = prepareProfiles(config, activeId, customEndpoints.value)
    if (profiles.some(p => !taskIds.value.includes(p.id) && taskNames.includes(p.name)
      && !saved.value?.config.profiles.some(existing => existing.id === p.id && existing.name === p.name))) {
      throw new Error('经济模型和知识图谱模型是任务专用名称，请修改档案名称')
    }
    const active = profiles.find(p => p.id === activeId)
    if (activate && (!active?.model || !hasOwnCredentials(active))) {
      throw new Error('启用前请填写 API Key 和模型 ID')
    }
    const previous = selectedId.value
    saved.value = await llmControlApi.saveConfig({ ...config, active_profile_id: activeId, profiles })
    restore(true)
    if (draft.value?.profiles.some(p => p.id === previous)) select(previous)
    message.success(activate ? '已保存并切换主力模型' : '配置已保存')
  } catch (error) {
    feedback.value = { type: 'error', text: formatApiError(error, '保存失败，草稿已保留') }
  } finally {
    busyTarget.value = ''
  }
}

watch(draft, () => { feedback.value = undefined }, { deep: true })
watch(
  () => [current.value?.protocol, current.value?.base_url, current.value?.preset_key],
  (next, prev) => {
    if (prev && next[0] === prev[0] && next[1] === prev[1] && next[2] === prev[2]) return
    singleModels.value = loadCachedFor(current.value, task.value)
  },
)

watch(
  () => [main.value?.protocol, main.value?.base_url, main.value?.preset_key, main.value?.api_key],
  (next, prev) => {
    if (prev && next[0] === prev[0] && next[1] === prev[1] && next[2] === prev[2] && next[3] === prev[3]) return
    const endpointChanged = !prev || next[0] !== prev[0] || next[1] !== prev[1] || next[2] !== prev[2]
    if (endpointChanged) {
      sharedModels.value = loadCachedFor(main.value)
    }
    gatewayFeedback.value = undefined
    if (main.value) roleFeedback.value[main.value.id] = undefined
    for (const id of taskIds.value) {
      if (id && !customEndpoints.value[id]) roleFeedback.value[id] = undefined
    }
  },
)

watch(
  () => taskRoles.value.map(r => `${r.profile.id}|${r.profile.protocol}|${r.profile.base_url}|${r.profile.preset_key}|${r.profile.api_key}`),
  (next, prev) => {
    if (!prev) return
    next.forEach((sig, i) => {
      if (sig !== prev[i]) {
        const role = taskRoles.value[i]?.profile
        if (role) {
          const prevParts = (prev[i] ?? '').split('|')
          const nextParts = sig.split('|')
          const endpointChanged = prevParts[1] !== nextParts[1] || prevParts[2] !== nextParts[2] || prevParts[3] !== nextParts[3]
          if (endpointChanged && customEndpoints.value[role.id]) {
            roleModels.value[role.id] = loadCachedFor(role, true)
          }
          roleFeedback.value[role.id] = undefined
        }
      }
    })
  },
)

watch(
  () => [main.value?.model, ...taskRoles.value.map(r => r.profile.model)],
  (next, prev) => {
    if (!prev) return
    if (next[0] !== prev[0] && main.value) roleFeedback.value[main.value.id] = undefined
    taskRoles.value.forEach((r, i) => {
      if (next[i + 1] !== prev[i + 1]) roleFeedback.value[r.profile.id] = undefined
    })
  },
)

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
header, footer, h3, .profile-head, .switcher, .meta, .local-note {
  display: flex;
  gap: 8px;
  align-items: center;
}
header, footer, .meta { justify-content: space-between; flex-wrap: wrap }
h3 { margin: 0; font-size: var(--font-size-section); font-weight: var(--font-weight-strong) }
h3 .n-icon { color: var(--color-brand); font-size: var(--font-size-heading) }
h4 { margin: 0; font-size: var(--font-size-body); font-weight: var(--font-weight-strong); color: var(--app-text-primary) }
button { font: inherit; cursor: pointer; color: inherit; background: none; border: none }
button:disabled { cursor: default }
.switcher {
  background: var(--app-surface-subtle);
  border-radius: 8px;
  padding: 3px;
  border: 1px solid var(--app-border);
  gap: 2px;
}
.switcher button {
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
.hint, aside p, .meta, .local-note { margin: 8px 0 0; font-size: var(--font-size-caption); color: var(--app-text-muted); overflow-wrap: anywhere }
.profile-head { margin: 10px 0; padding-top: 10px; border-top: 1px solid var(--app-border); gap: 12px }
.profile-head strong { margin-right: auto; overflow-wrap: anywhere }
.gateway-section, .roles-section { display: grid; gap: 12px }
.gateway-section { padding-bottom: 14px; border-bottom: 1px solid var(--app-border) }
.roles-section { margin-top: 14px; margin-bottom: 12px }
.section-bar {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.section-bar .hint { margin-top: 2px }
.fetched-note {
  margin: 0;
  font-size: var(--font-size-caption);
  color: var(--color-brand);
}
.gateway-alert {
  max-height: 96px;
  overflow-y: auto;
  overflow-wrap: anywhere;
}
.role-cards { display: grid; gap: 10px }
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

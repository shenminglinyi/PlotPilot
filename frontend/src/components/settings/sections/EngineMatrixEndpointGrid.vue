<template>
  <div class="endpoint">
    <label>
      <span>服务商预设</span>
      <n-select :value="preset?.key ?? customPreset" :options="presetOptions" filterable
        :disabled="busy" @update:value="applyPreset" />
    </label>
    <label>
      <span>协议</span>
      <n-select :value="profile.protocol" :options="protocols" :disabled="busy" @update:value="setProtocol" />
    </label>
    <label class="wide">
      <span>接口地址 <small>Base URL</small></span>
      <n-input :value="profile.base_url" :placeholder="urlPlaceholder" :disabled="busy"
        @update:value="setURL" @focus="originalURL = profile.base_url" @blur="finishURL" />
      <small v-if="preset?.tags.includes('plan') || preset?.tags.includes('local') || preset?.key === 'doubao-ark'">{{ preset.description }}</small>
    </label>
    <label class="wide">
      <span class="model-label">API Key
        <n-button text size="tiny" :disabled="busy" @click.prevent="profile.api_key = ''; profile.clear_api_key = true">
          清除已存密钥
        </n-button>
      </span>
      <n-input v-model:value="profile.api_key" @update:value="profile.clear_api_key = false" type="password" show-password-on="click"
        :input-props="{ autocomplete: 'new-password' }" :disabled="busy"
        :placeholder="profile.protocol === 'openai' && isLocalGateway(profile.base_url) ? '本机服务未开启认证时可留空' : task ? '同一协议和地址可留空，沿用主力密钥' : '填写当前服务商的密钥'" />
      <small v-if="profile.clear_api_key">保存后将清除本档案的密钥。</small>
    </label>
    <div v-if="!hideModel" class="wide">
      <div class="model-label">
        <span>模型 ID</span>
        <n-button text type="primary" size="small" :disabled="busy || !canFetch" :loading="fetching" @click="emit('fetch')">
          <template #icon><n-icon><RefreshOutline /></n-icon></template>
          获取模型列表
        </n-button>
      </div>
      <n-auto-complete :value="profile.model" :options="modelOptions" :get-show="() => modelOptions.length > 0"
        clearable :disabled="busy"
        :placeholder="task ? '留空时该任务使用主力模型' : preset?.default_model || '输入模型 ID 或从列表选择'"
        @update:value="profile.model = $event ?? ''" />
      <small v-if="models.length">已获取 {{ models.length }} 个模型，输入关键词可筛选。</small>
    </div>
    <label v-if="profile.protocol === 'openai'" :class="{ wide: !showThinking }">
      <span>请求接口</span>
      <n-select v-model:value="profile.api_id" :disabled="busy" :options="apiOptions" />
    </label>
    <label v-if="showThinking">
      <span>思考强度</span>
      <n-select :value="thinking" :options="thinkingOptions" :disabled="busy" @update:value="setThinking" />
    </label>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useMessage } from 'naive-ui'
import {
  Refresh as RefreshOutline,
} from '@/components/icons'
import type { LLMPreset, LLMProtocol, ModelItem } from '@/api/llmControl'
import { isLocalGateway, customPreset, matchPreset, parseExtra, type ProfileDraft } from '@/components/workbench/llmProfiles'

const profile = defineModel<ProfileDraft>({ required: true })
const props = defineProps<{
  task: boolean
  busy: boolean
  canFetch: boolean
  fetching: boolean
  presets: LLMPreset[]
  models: ModelItem[]
  hideModel?: boolean
}>()
const emit = defineEmits<{ fetch: [] }>()
const message = useMessage()
const originalURL = ref('')
const protocols = [
  { label: 'OpenAI 兼容', value: 'openai' },
  { label: 'Claude / Anthropic', value: 'anthropic' },
  { label: 'Gemini', value: 'gemini' },
]
const apiOptions = [
  { label: '自动选择', value: '' },
  { label: 'Chat Completions', value: 'openai_chat' },
  { label: 'Responses', value: 'openai_responses' },
]
const thinkingOptions = [
  { label: '跟随模型', value: 'auto' }, { label: '关闭', value: 'off' },
  { label: '低', value: 'low' }, { label: '中', value: 'medium' },
  { label: '高', value: 'high' }, { label: '最高', value: 'max' },
]
const preset = computed(() => matchPreset(profile.value, props.presets))
const presetOptions = computed(() => props.presets.map(item => ({
  value: item.key, label: item.key === customPreset ? '自定义网关' : item.label,
})))
const urlPlaceholder = computed(() => {
  if (preset.value) return preset.value.default_base_url
  if (props.task) return '同协议留空时沿用主力地址'
  return '填写服务商提供的完整地址'
})
const modelOptions = computed(() => {
  const term = profile.value.model.trim().toLowerCase()
  return props.models.filter(item => item.id.toLowerCase().includes(term))
    .map(item => ({ label: item.id, value: item.id }))
})
const showThinking = computed(() => preset.value?.tags.includes('plan')
  && profile.value.model.trim() === 'ark-code-latest' && profile.value.api_id !== 'openai_responses')
const thinking = computed(() => {
  try {
    const body = parseExtra(profile.value.json.extra_body, 'extra_body')
    const mode = (body.thinking as { type?: string })?.type
    if (mode === 'disabled') return 'off'
    return String(body.reasoning_effort ?? 'auto')
  } catch {
    return 'auto'
  }
})
function setThinking(level: string) {
  try {
    const body = parseExtra(profile.value.json.extra_body, 'extra_body')
    delete body.thinking
    delete body.reasoning_effort
    if (level !== 'auto') body.thinking = { type: level === 'off' ? 'disabled' : 'enabled' }
    if (level !== 'auto' && level !== 'off') body.reasoning_effort = level
    profile.value.json.extra_body = JSON.stringify(body, null, 2)
  } catch {
    message.error('请先修正高级参数中的 extra_body')
  }
}

function clearCredentials() {
  const draft = profile.value
  if (draft.api_key || draft.json.extra_headers !== '{}' || draft.json.extra_query !== '{}') {
    message.info('网关已更换，请重新填写密钥和鉴权参数。可撤销更改。')
  }
  draft.api_key = ''
  draft.clear_api_key = false
  draft.json.extra_headers = '{}'
  draft.json.extra_query = '{}'
}

function applyPreset(key: string) {
  const next = props.presets.find(item => item.key === key)
  if (!next || next.key === preset.value?.key) return
  const draft = profile.value
  if (draft.base_url !== next.default_base_url || draft.protocol !== next.protocol) clearCredentials()
  if (draft.name.startsWith('新配置') || draft.name === preset.value?.label) {
    draft.name = key === customPreset ? '自定义网关' : next.label
  }
  draft.preset_key = key
  draft.protocol = next.protocol
  draft.base_url = next.default_base_url
  draft.model = next.default_model
  draft.api_id = ''
  draft.json.extra_body = '{}'
}

function setProtocol(protocol: LLMProtocol) {
  const draft = profile.value
  draft.protocol = protocol
  draft.api_id = ''
  draft.preset_key = preset.value?.key ?? customPreset
}

function setURL(value: string) {
  profile.value.base_url = value
  profile.value.preset_key = value.trim() ? preset.value?.key ?? customPreset : customPreset
}

function finishURL() {
  const root = (url: string) => url.trim().replace(/\/+$/, '').replace(/\/(chat\/completions|responses)$/i, '')
  if (root(originalURL.value) !== root(profile.value.base_url)) {
    clearCredentials()
    profile.value.api_id = ''
  }
  originalURL.value = profile.value.base_url
}
</script>

<style scoped>
.endpoint {
  display: grid;
  grid-template-columns: 1.25fr 1fr;
  gap: 11px;
}
.endpoint > * { display: grid; align-content: start; min-width: 0; gap: 5px }
.wide { grid-column: 1 / -1 }
.endpoint > label > span, .model-label { font-size: var(--font-size-label); font-weight: var(--font-weight-strong); color: var(--app-text-secondary) }
.model-label { display: flex; justify-content: space-between; align-items: center }
small { font-size: var(--font-size-caption); font-weight: var(--font-weight-body); line-height: var(--line-height-ui); color: var(--app-text-muted) }
@container llm (max-width: 490px) {
  .endpoint { grid-template-columns: 1fr }
}
</style>

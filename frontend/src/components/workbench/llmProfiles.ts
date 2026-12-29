import type { LLMControlConfig, LLMProfile, LLMPreset, LLMProtocol, ModelItem } from '@/api/llmControl'
import { storageKeys } from '@/config/storageKeys'
import { DEFAULT_MAX_OUTPUT_TOKENS } from '@/constants/llm'

export const taskNames = ['经济模型', '知识图谱模型']
export const customPreset = 'custom-openai-compatible'
export const extraFields = ['extra_headers', 'extra_query', 'extra_body'] as const
export type ExtraField = typeof extraFields[number]
export type ProfileDraft = LLMProfile & { json: Record<ExtraField, string> }
export type DraftConfig = Omit<LLMControlConfig, 'profiles'> & { profiles: ProfileDraft[] }

export function createProfile(name: string, protocol: LLMProtocol = 'openai'): ProfileDraft {
  return toDraft({
    id: globalThis.crypto?.randomUUID?.() ?? 'profile-' + Date.now() + '-' + name,
    name, protocol, preset_key: customPreset, base_url: '', model: '', api_key: '',
    api_id: '', use_legacy_chat_completions: false,
    temperature: 0.7, max_tokens: DEFAULT_MAX_OUTPUT_TOKENS, timeout_seconds: 300,
    notes: '', extra_headers: {}, extra_body: {}, extra_query: {},
  })
}

export function toDraft(profile: LLMProfile): ProfileDraft {
  const json = {
    extra_headers: JSON.stringify(profile.extra_headers, null, 2),
    extra_query: JSON.stringify(profile.extra_query, null, 2),
    extra_body: JSON.stringify(profile.extra_body, null, 2),
  }
  const api_id = profile.api_id || (profile.use_legacy_chat_completions ? 'openai_chat' : '')
  return { ...profile, api_id, json }
}

export function parseExtra(text: string, field: ExtraField): Record<string, unknown> {
  const data = JSON.parse(text.trim() || '{}')
  if (!data || typeof data !== 'object' || Array.isArray(data)) {
    throw new Error(field + ' 必须是 JSON 对象')
  }
  if (field === 'extra_headers' && Object.values(data).some(v => typeof v !== 'string')) {
    throw new Error('请求头的值必须是字符串')
  }
  return data
}

export function toProfile(draft: ProfileDraft): LLMProfile {
  const { json, ...profile } = draft
  try {
    for (const field of extraFields) {
      const parsed = parseExtra(json[field], field)
      if (field === 'extra_headers') profile.extra_headers = parsed as Record<string, string>
      else profile[field] = parsed
    }
  } catch (error) {
    const reason = error instanceof SyntaxError ? '请检查高级参数的 JSON 格式' : String(error)
    throw new Error('「' + profile.name + '」' + reason)
  }
  profile.use_legacy_chat_completions = profile.api_id === 'openai_chat'
  profile.name = profile.name.trim()
  profile.model = profile.model.trim()
  profile.api_key = profile.api_key.trim()
  profile.base_url = profile.base_url.trim()
  return profile
}

export function matchPreset(profile: LLMProfile, presets: LLMPreset[]) {
  const base = profile.base_url.trim().replace(/\/+$/, '').replace(/\/(chat\/completions|responses|v1\/messages|models)$/i, '')
  return presets.find(p => p.protocol === profile.protocol && p.default_base_url &&
    (base ? p.default_base_url === base : p.key === profile.preset_key))
}

export function apiLabel(api: string) {
  const labels: Record<string, string> = {
    openai_chat: 'Chat Completions', openai_responses: 'Responses',
    anthropic: 'Anthropic Messages', gemini: 'Gemini', openai: 'OpenAI 兼容',
  }
  return labels[api] || api
}

export function isLocalGateway(base: string): boolean {
  try {
    const url = new URL(base)
    return ['http:', 'https:'].includes(url.protocol) && !url.username && !url.password &&
      ['127.0.0.1', 'localhost', '[::1]'].includes(url.hostname) && url.port !== '0'
  } catch {
    return false
  }
}

export function normalizeGatewayUrl(url: string): string {
  return url.trim().replace(/\/+$/, '')
}

export function hasOwnCredentials(
  profile: Pick<LLMProfile, 'api_key' | 'protocol' | 'base_url'>,
): boolean {
  return Boolean(profile.api_key.trim())
    || (profile.protocol === 'openai' && isLocalGateway(profile.base_url))
}

export function canConnectProfile(
  profile: Pick<LLMProfile, 'api_key' | 'protocol' | 'base_url'> | undefined,
  main: Pick<LLMProfile, 'api_key' | 'protocol' | 'base_url'> | undefined,
  isTask: boolean,
): boolean {
  if (!profile) return false
  if (hasOwnCredentials(profile)) return true
  if (!isTask || !main || main.protocol !== profile.protocol) return false
  const roleNormUrl = normalizeGatewayUrl(profile.base_url)
  const mainNormUrl = normalizeGatewayUrl(main.base_url)
  return (!roleNormUrl || roleNormUrl === mainNormUrl) && hasOwnCredentials(main)
}

// An explicit URL pins the task even if it currently matches the main gateway.
export function hasCustomEndpoint(role: LLMProfile, main: LLMProfile | undefined): boolean {
  return Boolean(role.base_url.trim() || role.api_key.trim() || role.api_id
    || role.use_legacy_chat_completions
    || (role.preset_key && role.preset_key !== customPreset)
    || (main && role.protocol !== main.protocol))
}

export function prepareProfiles(
  config: DraftConfig,
  activeId: string | null,
  customEndpoints: Record<string, boolean>,
): LLMProfile[] {
  const active = config.profiles.find(p => p.id === activeId)
  return config.profiles.map(draft => {
    const profile = toProfile(draft)
    // Missing entries are regular saved profiles, never task overrides.
    return active && profile.id !== activeId && customEndpoints[profile.id] === false
      ? normalizeSharedTaskProfile(profile, active)
      : profile
  })
}

export function normalizeSharedTaskProfile(
  role: LLMProfile,
  main: Pick<LLMProfile, 'protocol'>,
): LLMProfile {
  return {
    ...role,
    protocol: main.protocol,
    preset_key: customPreset,
    base_url: '',
    api_key: '',
    clear_api_key: true,
    api_id: '',
    use_legacy_chat_completions: false,
  }
}

const MAX_CACHED_GATEWAYS = 20

interface CachedGatewayModels {
  ids: string[]
  updatedAt: number
}

function defaultStorage(): Pick<Storage, 'getItem' | 'setItem'> | undefined {
  try {
    return globalThis.localStorage
  } catch {
    return undefined
  }
}

const defaults: Record<LLMProtocol, string> = {
  openai: 'https://api.openai.com/v1',
  anthropic: 'https://api.anthropic.com',
  gemini: 'https://generativelanguage.googleapis.com/v1beta',
}

type Gateway = Pick<LLMProfile, 'protocol' | 'base_url' | 'preset_key' | 'api_key'>

// Match infrastructure/ai/url_utils.py before resolving a task's inherited endpoint.
function gatewayRoot(profile: Gateway, presets: LLMPreset[]) {
  const protocol = profile.protocol
  let url = normalizeGatewayUrl(profile.base_url)
  if (!url) {
    const preset = presets.find(p => p.protocol === protocol && p.key === profile.preset_key)
    url = normalizeGatewayUrl(preset?.default_base_url || '')
  }
  if (!url) return ''
  if (protocol === 'anthropic') return url.replace(/\/(v1\/messages|v1\/models|v1|messages)$/i, '').replace(/\/+$/, '')
  if (protocol === 'gemini') return url.replace(/\/models$/i, '').replace(/\/+$/, '')
  if (!url.includes('://')) url = 'https://' + url
  url = url.replace(/\/(chat\/completions|responses|completions|models|embeddings)$/i, '').replace(/\/+$/, '')
  return /^https?:\/\/api\.(openai|deepseek)\.com$/i.test(url) ? url + '/v1' : url
}

// In-memory identity only. Never write this string to storage or logs.
export function catalogIdentity(profile: Gateway, presets: LLMPreset[], main?: Gateway): string {
  const own = gatewayRoot(profile, presets)
  const parent = main?.protocol === profile.protocol ? gatewayRoot(main, presets) : ''
  const inherit = main?.protocol === profile.protocol && (!own || own === parent)
  const endpoint = own || parent || defaults[profile.protocol]
  const token = profile.api_key.trim() || (inherit ? main.api_key.trim() : '')
  return JSON.stringify([profile.protocol, endpoint, token])
}

export async function gatewayCacheKey(identity: string): Promise<string> {
  try {
    const hash = await globalThis.crypto.subtle.digest('SHA-256', new TextEncoder().encode(identity))
    return Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2, '0')).join('')
  } catch {
    // Non-secure browser contexts can still use the in-memory list.
    return ''
  }
}

function readCatalogMap(storage = defaultStorage()): Record<string, CachedGatewayModels> {
  if (!storage) return {}
  try {
    const raw = storage.getItem(storageKeys.llmModelCatalog)
    if (!raw) return {}
    const parsed = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {}
    return parsed as Record<string, CachedGatewayModels>
  } catch {
    return {}
  }
}

export function readCachedModels(
  key: string,
  storage: Pick<Storage, 'getItem' | 'setItem'> | undefined = defaultStorage(),
): ModelItem[] {
  if (!key) return []
  const entry = readCatalogMap(storage)[key]
  if (!entry || !Array.isArray(entry.ids)) return []
  const seen = new Set<string>()
  const items: ModelItem[] = []
  for (const rawId of entry.ids) {
    if (typeof rawId !== 'string') continue
    const id = rawId.trim()
    if (!id || seen.has(id)) continue
    seen.add(id)
    items.push({ id, name: id, owned_by: '' })
  }
  return items
}

export function writeCachedModels(
  key: string,
  items: ModelItem[],
  storage: Pick<Storage, 'getItem' | 'setItem'> | undefined = defaultStorage(),
): void {
  if (!key || !storage) return
  const seen = new Set<string>()
  const ids: string[] = []
  for (const item of items) {
    const id = item.id.trim()
    if (!id || seen.has(id)) continue
    seen.add(id)
    ids.push(id)
  }
  const catalog = readCatalogMap(storage)
  catalog[key] = { ids, updatedAt: Date.now() }
  const entries = Object.entries(catalog)
    .sort((a, b) => (b[1]?.updatedAt ?? 0) - (a[1]?.updatedAt ?? 0))
    .slice(0, MAX_CACHED_GATEWAYS)
  try {
    storage.setItem(storageKeys.llmModelCatalog, JSON.stringify(Object.fromEntries(entries)))
  } catch {
    // Ignore storage quota or private-mode errors.
  }
}

export function buildModelSelectOptions(
  models: ModelItem[],
  currentModel: string,
): Array<{ label: string; value: string }> {
  const seen = new Set<string>()
  const options: Array<{ label: string; value: string }> = []
  const current = currentModel.trim()
  for (const item of models) {
    const id = item.id.trim()
    if (!id || seen.has(id)) continue
    seen.add(id)
    options.push({ label: id, value: id })
  }
  if (current && !seen.has(current)) {
    options.unshift({ label: current, value: current })
  }
  return options
}

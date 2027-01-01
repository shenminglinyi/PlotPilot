/**
 * 云端广场（线上提示词广场）API：全部经本地内核 /cloud/* 代理。
 *
 * 数据流：前端 → 本地后端 /api/v1/cloud/proxy → https://vibmood.com。
 * 凭证只保存在本地内核，按操作校验目标路径。
 * 公开目录和热榜可匿名浏览，互动需登录。
 */
import { fetchJson, HttpError } from './http'

// ── 类型（只取 UI 渲染用到的字段子集） ──

export interface SquareGenre {
  slug: string
  label: string
  english_label?: string
  description?: string
  accent?: string
}

export interface SquareAssetMetrics {
  applied_novel_count?: number
  confirmed_novel_count?: number
}

export interface SquareVariableSpec {
  key: string
  label?: string
  required?: boolean
}

export interface SquareDocument {
  key: string
  locked?: boolean
  filled?: boolean
  markdown?: string
  content?: string
}

export interface SquareAsset {
  id: string
  version?: string
  title: string
  summary?: string
  asset_type?: string
  zone?: string
  zone_label?: string
  slot_key?: string
  produces_document?: string
  genre_tags?: string[]
  genre_slugs?: string[]
  hook_tags?: string[]
  stage_tags?: string[]
  variables?: SquareVariableSpec[]
  template_text?: string
  structured_payload?: Record<string, unknown>
  documents?: SquareDocument[]
  slots?: SquareDocument[]
  sample_excerpt?: string
  has_prompt_source?: boolean
  metrics?: SquareAssetMetrics
}

export interface SquareAssetList {
  assets: SquareAsset[]
  next_cursor?: string
  total_visible_hint?: number
  viewer_tier?: string
}

export interface SquareAuthorCard {
  pen_name?: string
  display_name?: string
  grade_label?: string
  grade?: string
  avatar_url?: string
}

export interface SquareCommunityAsset {
  id: string
  creator_user_id?: string
  visibility?: string
  review_status?: string
  safe_sample?: string
  ai_disclosure?: string
  counters?: Record<string, number>
  successful_run_rate?: number
  rank_score?: number
  published_at?: number
  updated_at?: number
  asset?: SquareAsset
  author?: SquareAuthorCard
  title?: string
  summary?: string
}

export interface SquareCommunityList {
  assets: SquareCommunityAsset[]
  next_cursor?: string
}

export interface HotNovelItem {
  source_key: string
  source_label: string
  rank: number
  title: string
  author?: string | null
  category?: string | null
  url?: string | null
  intro?: string | null
  hot_value?: string | null
  tags?: string[]
}

export interface HotNovelSourceSnapshot {
  source_key: string
  source_label: string
  platform?: string
  period?: string
  items: HotNovelItem[]
  error?: string | null
}

export interface HotNovelTerm {
  term: string
  kind?: string
  item_count?: number
  score?: number
}

export interface HotNovelFeed {
  generated_at?: string
  highlights?: HotNovelItem[]
  terms?: HotNovelTerm[]
  sources?: HotNovelSourceSnapshot[]
}

export interface CloudSessionStatus {
  logged_in: boolean
  origin: string
  session_revision?: string
  persistence?: 'system' | 'memory'
  notice?: string
  username?: string
  display_name?: string
  user_id?: string
}

// ── 代理底层 ──

interface CloudProxyEnvelope {
  status_code: number
  body: { data?: unknown; detail?: string; message?: string } & Record<string, unknown>
}

/** 云端下发/服务端管控的机器码：管理端斩断开源端广场 */
export const KERNEL_SQUARE_SUSPENDED_DETAIL = 'kernel_square_suspended'

/** 云端不可达/会话失效等本地代理错误 */
export class CloudSquareError extends Error {
  /**
   * - 'suspended'：管理端斩断（上游 403 + kernel_square_suspended）
   * - 'unreachable'：本地内核/网络不可达
   * - 'auth'：需登录云端
   * - 'upstream'：云端 4xx/5xx
   * - 'unknown'：未知
   */
  kind: 'suspended' | 'unreachable' | 'auth' | 'upstream' | 'unknown'
  upstreamStatus?: number

  constructor(kind: CloudSquareError['kind'], message: string, upstreamStatus?: number) {
    super(message)
    this.name = 'CloudSquareError'
    this.kind = kind
    this.upstreamStatus = upstreamStatus
  }
}

async function cloudGet<T>(
  path: string,
  params?: Record<string, string | number | undefined>,
  signal?: AbortSignal,
): Promise<T> {
  const cleaned: Record<string, string | number> = {}
  for (const [k, v] of Object.entries(params ?? {})) {
    if (v !== undefined && v !== null && v !== '') cleaned[k] = v
  }
  let envelope: CloudProxyEnvelope
  try {
    envelope = await fetchJson<CloudProxyEnvelope>('/api/v1/cloud/proxy', {
      method: 'POST',
      body: { method: 'GET', path, params: cleaned },
      signal,
      timeoutMs: 30_000,
    })
  } catch (e) {
    if (e instanceof HttpError) {
      if (e.status === 401) throw new CloudSquareError('auth', '尚未登录云端', 401)
      throw new CloudSquareError('unreachable', '本地内核不可达', e.status)
    }
    throw new CloudSquareError('unknown', e instanceof Error ? e.message : String(e))
  }
  const upstream = envelope.status_code
  if (upstream >= 500) {
    throw new CloudSquareError('upstream', `云端服务异常（${upstream}）`, upstream)
  }
  if (upstream === 403 && envelope.body?.detail === KERNEL_SQUARE_SUSPENDED_DETAIL) {
    // 管理端斩断：整页显示「线上暂未提供服务，静待～」，不是登录问题
    throw new CloudSquareError(
      'suspended',
      envelope.body?.message || '线上暂未提供服务，静待～',
      upstream,
    )
  }
  if (upstream === 401) {
    throw new CloudSquareError('auth', envelope.body?.detail || '需要登录云端', upstream)
  }
  if (upstream === 404) {
    throw new CloudSquareError('upstream', '云端暂无此内容', 404)
  }
  if (upstream < 200 || upstream >= 300 || !envelope.body?.data) {
    throw new CloudSquareError('upstream', envelope.body?.detail || '社区响应异常，请稍后重试', upstream)
  }
  return envelope.body.data as T
}

async function cloudPost(path: string, body: Record<string, unknown>, sessionRevision: string): Promise<void> {
  if (!sessionRevision) throw new CloudSquareError('auth', '请刷新社区登录状态后重试')
  try {
    const response = await fetchJson<CloudProxyEnvelope>('/api/v1/cloud/proxy', {
      method: 'POST',
      body: { method: 'POST', path, body, session_revision: sessionRevision },
      timeoutMs: 20_000,
    })
    if (response.status_code < 200 || response.status_code >= 300) {
      throw new CloudSquareError(response.status_code === 401 ? 'auth' : 'upstream',
        typeof response.body.detail === 'string' ? response.body.detail : '提交失败，请稍后重试', response.status_code)
    }
  } catch (e) {
    if (e instanceof CloudSquareError) throw e
    if (e instanceof HttpError) {
      if (e.status === 401) throw new CloudSquareError('auth', '尚未登录云端', 401)
      throw new CloudSquareError('unreachable', '本地内核不可达', e.status)
    }
    throw new CloudSquareError('unknown', e instanceof Error ? e.message : String(e))
  }
}

// ── 会话 ──

export async function fetchCloudSession(): Promise<CloudSessionStatus> {
  const res = await fetchJson<{ data: CloudSessionStatus }>('/api/v1/cloud/session')
  return res.data
}

export async function loginCloudSession(username: string, password: string): Promise<CloudSessionStatus> {
  try {
    const res = await fetchJson<{ data: CloudSessionStatus }>('/api/v1/cloud/session', {
      method: 'POST',
      body: { username, password },
    })
    return res.data
  } catch (error) {
    if (error instanceof HttpError && error.status === 401) throw new Error('登录未成功，请检查账号、密码和设备状态。')
    throw new Error('社区登录服务暂不可用，请稍后重试。')
  }
}

export async function logoutCloudSession(): Promise<CloudSessionStatus> {
  const res = await fetchJson<{ data: CloudSessionStatus }>('/api/v1/cloud/session', { method: 'DELETE' })
  return res.data
}

// ── 目录面（公开，匿名可读） ──

const genresCache: { at: number; data: SquareGenre[] } = { at: 0, data: [] }
const GENRES_TTL_MS = 5 * 60 * 1000

export async function fetchSquareGenres(force = false): Promise<SquareGenre[]> {
  if (!force && genresCache.data.length && Date.now() - genresCache.at < GENRES_TTL_MS) {
    return genresCache.data
  }
  const data = await cloudGet<{ genres: SquareGenre[] }>('/api/v1/prompt-square/genres')
  genresCache.data = data.genres ?? []
  genresCache.at = Date.now()
  return genresCache.data
}

export const settingLabels = {
  work: '作品设定',
  resource: '资源设定',
  stage: '阶段故事设定',
} as const

export type ResourceUse = keyof typeof settingLabels | 'writing_style' | ''

export interface SquareAssetQuery {
  q?: string
  genre?: string
  use?: ResourceUse
  cursor?: string
  limit?: number
}

export async function fetchSquareAssets(query: SquareAssetQuery = {}, signal?: AbortSignal): Promise<SquareAssetList> {
  return cloudGet<SquareAssetList>('/api/v1/prompt-square/assets', {
    q: query.q,
    genre: query.genre,
    zone: query.use === 'writing_style' ? 'writing_style' : undefined,
    slot: query.use && query.use !== 'writing_style' ? query.use : undefined,
    cursor: query.cursor,
    limit: query.limit ?? 24,
  }, signal)
}

export interface SquareCommunityQuery {
  kind?: 'book_seed'
  q?: string
  zone?: string
  genre?: string
  sort?: 'hot' | 'recent' | 'discussed'
  cursor?: string
  limit?: number
}

export async function fetchSquareCommunity(query: SquareCommunityQuery = {}, signal?: AbortSignal): Promise<SquareCommunityList> {
  let cursor = query.cursor
  // Filtered pages can be empty while a later page still has public resources.
  for (let page = 0; ; page++) {
    const data = await cloudGet<SquareCommunityList>('/api/v1/prompt-square/community/assets', {
      q: query.q, zone: query.zone, genre: query.genre, kind: query.kind, sort: query.sort ?? 'hot',
      cursor, limit: query.limit ?? 30,
    }, signal)
    if (!Array.isArray(data.assets)) throw new CloudSquareError('upstream', '社区列表格式异常，请稍后重试')
    if (data.assets.length || !data.next_cursor || data.next_cursor === cursor || page >= 3) return data
    cursor = data.next_cursor
  }
}

export async function fetchSquareCommunityDetail(id: string, signal?: AbortSignal, purpose?: 'open_book'): Promise<SquareCommunityAsset> {
  const data = await cloudGet<{ asset: SquareCommunityAsset }>(
    `/api/v1/prompt-square/community/assets/${encodeURIComponent(id)}`,
    purpose ? { purpose } : undefined,
    signal,
  )
  if (data.asset?.id !== id) throw new CloudSquareError('upstream', '社区详情与所选内容不符，请刷新')
  return data.asset
}

export type MaterialSubmission = { title: string; summary: string; idempotency_key: string } & (
  | { kind: 'book_seed'; work: string; resource: string; stage: string }
  | { kind: 'writing_style'; style: string }
)

export function submitSquareMaterial(body: MaterialSubmission, revision: string) {
  return cloudPost('/api/v1/prompt-square/community/submissions', body, revision)
}

// ── 热榜 ──

export async function fetchHotNovels(signal?: AbortSignal): Promise<HotNovelFeed> {
  return cloudGet<HotNovelFeed>('/api/v1/prompt-square/hot-novels', { limit: 20 }, signal)
}

// ── 社区互动（需登录） ──

export async function recordCommunityView(communityAssetId: string, revision: string): Promise<void> {
  await cloudPost(
    `/api/v1/prompt-square/community/assets/${encodeURIComponent(communityAssetId)}/events`,
    { event_type: 'view', idempotency_key: crypto.randomUUID() }, revision,
  )
}

export function saveCommunityAsset(id: string, revision: string) {
  return cloudPost('/api/v1/prompt-square/repository/assets', { asset_id: id }, revision)
}

export function submitCommunityComment(id: string, body: string, key: string, revision: string) {
  return cloudPost('/api/v1/prompt-square/community/assets/' + encodeURIComponent(id) + '/comments',
    { body, idempotency_key: key }, revision)
}

export interface CommunityComment {
  id: string
  author_name: string
  body: string
}

export function fetchCommunityComments(id: string, signal: AbortSignal) {
  return cloudGet<{ comments: CommunityComment[] }>(
    '/api/v1/prompt-square/community/assets/' + encodeURIComponent(id) + '/comments', { limit: 20 }, signal)
}

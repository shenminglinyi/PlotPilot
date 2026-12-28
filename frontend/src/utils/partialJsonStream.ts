import { getDimensionFieldOrder } from '@/domain/worldbuilding/contract'
import { WB_DIMS } from '@/onboarding/bibleSetupModel'

/** Preview unclosed JSON strings without admitting unverified data into saved records. */
const WB_FIELD_KEYS = Object.fromEntries(WB_DIMS.map(key => [key, getDimensionFieldOrder(key)]))

export interface WorldbuildingPartial {
  /** 文风公约（可含未闭合尾巴，用于打字机效果）；空串表示尚未出现 */
  style: string
  /** style 是否已完整闭合 */
  styleComplete: boolean
  writingDimension?: string
  /** 仅包含契约字段，最后一项可为尚未闭合的预览。 */
  dims: Record<string, Record<string, string>>
}

function unescapeJsonString(s: string): string {
  if (!s.includes('\\')) return s
  try { return JSON.parse('"' + s + '"') } catch { /* incomplete escape at chunk boundary */ }
  return s.replace(/\\\\/g, '\\').replace(/\\n/g, '\n').replace(/\\t/g, '\t').replace(/\\"/g, '"')
}

/** 扫描从 braceStart 的 `{` 到匹配 `}` 的结束下标（+1）；未闭合返回 -1 */
function scanBalancedBraceEnd(buf: string, braceStart: number): number {
  if (braceStart < 0 || braceStart >= buf.length || buf[braceStart] !== '{') return -1
  let depth = 0
  let inString = false
  let escape = false
  for (let i = braceStart; i < buf.length; i++) {
    const ch = buf[i]
    if (escape) { escape = false; continue }
    if (inString) {
      if (ch === '\\') escape = true
      else if (ch === '"') inString = false
      continue
    }
    if (ch === '"') { inString = true; continue }
    if (ch === '{') depth++
    else if (ch === '}') {
      depth--
      if (depth === 0) return i + 1
    }
  }
  return -1
}

/** 定位 `"key": {` 中 `{` 的下标；找不到返回 -1 */
function findKeyObjectBraceStart(buf: string, key: string): number {
  const m = buf.match(new RegExp(`"${key.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}"\\s*:\\s*\\{`))
  return m ? (m.index ?? -1) + m[0].length - 1 : -1
}

/** 定位 `"key": [` 中 `[` 的下标；找不到返回 -1 */
function findKeyArrayBracketStart(buf: string, key: string): number {
  const m = buf.match(new RegExp(`"${key.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}"\\s*:\\s*\\[`))
  return m ? (m.index ?? -1) + m[0].length - 1 : -1
}

/** 对象闭合后 JSON.parse；失败/非对象返回 null */
function tryParseJsonObject(buf: string, braceStart: number, braceEnd: number): Record<string, unknown> | null {
  const slice = buf.slice(braceStart, braceEnd)
  try {
    const parsed = JSON.parse(slice) as unknown
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
      return parsed as Record<string, unknown>
    }
  } catch { /* 未闭合或语法错误都按 null 处理 */ }
  return null
}

/** 从未闭合的对象片段里提取可预览的 `"key": "value"` 字符串对 */
function extractPreviewFields(objectBody: string, allowedKeys: string[] | null): Record<string, string> {
  const out: Record<string, string> = {}
  const re = /"([\w]+)"\s*:\s*"((?:[^"\\]|\\.)*)"/g
  let m: RegExpExecArray | null
  while ((m = re.exec(objectBody))) {
    const key = m[1]
    if (allowedKeys && !allowedKeys.includes(key)) continue
    out[key] = unescapeJsonString(m[2])
  }
  const tail = objectBody.match(/"(\w+)"\s*:\s*"((?:[^"\\]|\\.)*)$/)
  if (tail && (!allowedKeys || allowedKeys.includes(tail[1])) && tail[2]) {
    out[tail[1]] = unescapeJsonString(tail[2])
  }
  return out
}

/** 提取 `"style": "..."`：闭合取全量，未闭合取已到达尾巴（打字机效果） */
function extractStyleString(buf: string): { value: string; complete: boolean } {
  const complete = buf.match(/"style"\s*:\s*"((?:[^"\\]|\\.)*)"/)
  if (complete) return { value: unescapeJsonString(complete[1]), complete: true }
  const tail = buf.match(/"style"\s*:\s*"((?:[^"\\]|\\.)*)$/)
  if (tail) return { value: unescapeJsonString(tail[1]), complete: false }
  return { value: '', complete: false }
}

/**
 * 从（可能是部分的）LLM 输出中增量提取世界观。
 *
 * 兼容两种输出形态：
 * 1. 直接输出五维根对象（`{"core_rules": {...}, ...}`——SSE 分维生成的形态）
 * 2. 包一层 `worldbuilding` 键（invocation 一次性模板输出形态，`{"style": "...", "worldbuilding": {...}}`）
 */
export function extractWorldbuildingPartial(raw: string): WorldbuildingPartial {
  const result: WorldbuildingPartial = { style: '', styleComplete: false, dims: {} }
  let buf = raw.trim()
  if (!buf) return result

  // 剥掉 markdown 代码栅栏
  const fenced = buf.match(/```(?:json)?\s*([\s\S]*?)(?:```|$)/i)
  if (fenced?.[1]) buf = fenced[1].trim()

  const style = extractStyleString(buf)
  result.style = style.value
  result.styleComplete = style.complete

  // 若存在 "worldbuilding": { 包装，则下钻其内部（未闭合也照用片段）
  const wrapper = findKeyObjectBraceStart(buf, 'worldbuilding')
  const body = wrapper >= 0 ? buf.slice(wrapper + 1) : buf

  for (const dimKey of WB_DIMS) {
    const fieldKeys = WB_FIELD_KEYS[dimKey]
    const brace = findKeyObjectBraceStart(body, dimKey)
    if (brace < 0) continue
    const end = scanBalancedBraceEnd(body, brace)
    if (end >= 0) {
      const obj = tryParseJsonObject(body, brace, end)
      if (obj) {
        const fields: Record<string, string> = {}
        for (const [k, v] of Object.entries(obj)) {
          if (fieldKeys.includes(k) && (typeof v === 'string') && v.trim()) fields[k] = v
        }
        if (Object.keys(fields).length) result.dims[dimKey] = fields
        continue
      }
    }
    // 未闭合：提取可预览的字符串字段（出一个渲染一个）
    const partial = extractPreviewFields(body.slice(brace + 1), fieldKeys)
    const tail = body.slice(brace + 1).match(/"(\w+)"\s*:\s*"((?:[^"\\]|\\.)*)$/)
    if (tail && fieldKeys.includes(tail[1])) {
      result.writingDimension = dimKey
    }
    if (Object.keys(partial).length) result.dims[dimKey] = partial
  }
  return result
}

/** 维度契约字段是否已齐（用于把骨架点标成「已生成」） */
export function worldbuildingDimComplete(dimKey: string, fields: Record<string, string>): boolean {
  const required = WB_FIELD_KEYS[dimKey]
  if (!required?.length) return false
  return required.every(k => String(fields[k] || '').trim().length > 0)
}

/**
 * 从可能尚未闭合的数组中提取预览，允许先收到背景、再收到姓名。
 * 适用于 `"characters": [...]` / `"locations": [...]` 的逐个呈现。
 */
export function extractArrayObjectsPartial(
  raw: string,
  arrayKey: 'characters' | 'locations',
  cache?: ArrayCursor,
): Array<Record<string, unknown>> {
  let buf = raw.trimStart()
  if (!buf) return []
  const fenced = buf.match(/```(?:json)?\s*([\s\S]*?)(?:```|$)/i)
  if (fenced?.[1]) buf = fenced[1].trim()

  const bracket = buf.startsWith('[') ? 0 : findKeyArrayBracketStart(buf, arrayKey)
  if (bracket < 0) return []

  const resume = cache && cache.offset > bracket && buf.startsWith(cache.prefix)
  const items = resume ? cache.items.slice() : []
  let i = resume ? cache.offset : bracket + 1
  const len = buf.length
  while (i < len) {
    const ch = buf[i]
    if (ch === '{') {
      const end = scanBalancedBraceEnd(buf, i)
      if (end < 0) {
        // Only read fields on the item itself. A nested relationship can also have a name.
        const current = readOpenItem(buf, i + 1)
        if (Object.keys(current).length) items.push(current)
        break
      }
      const obj = tryParseJsonObject(buf, i, end)
      if (obj && typeof obj.name !== 'undefined') items.push(obj)
      if (cache) {
        cache.offset = end
        cache.prefix = buf.slice(0, end)
        cache.items = items.slice()
      }
      i = end
      continue
    }
    if (ch === ']') break // 数组闭合
    if (ch === '"') {
      // 跳过字符串字面量
      let j = i + 1
      while (j < len) {
        if (buf[j] === '\\') j += 2
        else if (buf[j] === '"') { j++; break }
        else j++
      }
      i = j
      continue
    }
    i++
  }
  return items
}

/** Hide serialized model output and expose only readable outline fields, in arrival order. */
export function outlinePreview(raw: string, labels: Record<string, string>): string {
  const text = raw.trim().replace(/^\x60{3}(?:json)?\s*/i, '')
  if (!text.startsWith('{') && !text.startsWith('[')) return text
  const parts: string[] = []
  for (const match of text.matchAll(/"(\w+)"\s*:\s*"((?:[^"\\]|\\.)*)(?:"|$)/g)) {
    const [, key, value] = match
    if (!value) continue
    if (key === 'label') parts.push(unescapeJsonString(value))
    else if (Object.hasOwn(labels, key)) parts.push(labels[key] + ' · ' + unescapeJsonString(value))
  }
  return parts.join('\n')
}

interface ArrayCursor {
  offset: number
  prefix: string
  items: Record<string, unknown>[]
}

/** Reuse completed records across frames. A new attempt may replace the prefix. */
export function arrayPreviewReader(key: 'characters' | 'locations') {
  const cursor: ArrayCursor = { offset: 0, prefix: '', items: [] }
  return (content: string) => extractArrayObjectsPartial(content, key, cursor)
}

const previewKeys = new Set([
  'name', 'role', 'type', 'location_type', 'description', 'appearance', 'personality',
  'background', 'core_motivation', 'inner_lack', 'core_belief', 'mental_state', 'mental_state_reason',
  'public_profile', 'hidden_profile', 'verbal_tic', 'idle_behavior', 'age', 'gender', 'want', 'flaw', 'need', 'ghost',
])

function readOpenItem(buf: string, offset: number) {
  const row: Record<string, string> = {}
  let depth = 0
  let key = ''
  for (let i = offset; i < buf.length; i++) {
    const ch = buf[i]
    if (ch === '{' || ch === '[') depth++
    else if (ch === '}' || ch === ']') depth--
    else if (ch === ',' && !depth) key = ''
    else if (ch === '"') {
      const start = ++i
      while (i < buf.length && buf[i] !== '"') {
        if (buf[i] === '\\') i++
        i++
      }
      if (depth) continue
      const value = buf.slice(start, i)
      if (!key) key = value
      else if (previewKeys.has(key) && value) row[key] = unescapeJsonString(value)
    }
  }
  return row
}

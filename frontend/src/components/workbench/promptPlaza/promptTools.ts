import type { CreateNodePayload, PromptNode, PromptVariable } from '@/api/llmControl'

import sample from '../../square/examples/input.json' with { type: 'json' }

export const excerpt = sample.chapter.content

const premise = '雾港的灯塔每逢大雾就会收到一封来自明天的信。林遥是今晚的守塔人。'
const outline = '林遥收到一封来信。她先护住孩子，随后听见停摆多年的挂钟重新走动。'
const character = [sample.character.name, sample.character.personality, '灯塔的守塔人'].join('，')
const examples = new Map(Object.entries({
  premise, outline, context: premise, story_context: premise, chapter_outline: outline,
  characters_section: character, 'characters.list': character, 'locations.list': '雾港、灯塔值班室',
  world_settings_section: premise, 'worldbuilding.content': premise, 'novel.premise': premise,
  'novel.title': '雾港来信', 'novel.world_preset': '海港小城，时间偶尔错位。',
  'novel.genre_major': '悬疑', 'novel.genre_theme': '时间谜题', 'novel.genre_label': '悬疑 · 时间谜题',
  'novel.writing_style': '克制的第三人称叙述，用动作表现人物。',
  'novel.story_structure': '三幕式', 'novel.pacing_control': '线索逐章揭开，章末留疑问。',
  target_chapters: '32', 'novel.target_chapters': '32', target_words: '2400',
  novel_title: '雾港来信', title: '夜航灯', chapter_title: '夜航灯', chapter_number: '1',
  chapter_text: excerpt, content: excerpt, chapter_content: excerpt, text: excerpt,
  character_name: '林遥', pov_character: '林遥', location: '灯塔值班室', tone: '警觉、克制',
  goal: '确认门外的人是否离开', description: '守塔人，沉着寡言。', genre: '悬疑',
}))

// Single pass. Preserve unknown expressions, JSON, and literal braces inside the inserted text.
const tokens = /\{\{[^{}]*\}\}|\{%[^{}]*%\}|\{#[^{}]*#\}|\{\s*[\p{L}_][\p{L}\p{N}_]*\s*\}/gu
const simple = /^\{\{?\s*([\p{L}_][\p{L}\p{N}_]*(?:\.[\p{L}_][\p{L}\p{N}_]*|\[-?\d+\])*)\s*\}?\}$/u

export function fieldsIn(text: string, declared: PromptVariable[] = []) {
  // Internal directive records hold configuration, not fillable form fields.
  const fields = new Map(declared.filter(field => !(field.name.startsWith('_') && 'value' in field))
    .map(field => [field.name, field]))
  for (const [raw] of text.matchAll(tokens)) {
    const key = simple.exec(raw)?.[1]
    if (key && !fields.has(key)) fields.set(key, { name: key, desc: '', type: 'string' })
  }
  return [...fields.values()]
}

const fieldNames: Record<string, string> = {
  novel_title: '书名', 'novel.title': '书名', chapter_title: '章节标题', chapter_number: '章节编号',
  character_name: '人物姓名', chapter_text: '章节正文', chapter_content: '章节正文', content: '正文',
  text: '文本', premise: '故事梗概', outline: '章节大纲', chapter_outline: '章节大纲', context: '上下文',
  location: '地点', title: '标题', tone: '语气', genre: '题材', goal: '目标', target_words: '目标字数',
}

export function previewFields(text: string, declared: PromptVariable[]) {
  const definitions = new Map(declared.map(field => [field.name, field]))
  return fieldsIn(text).map(({ name }) => {
    const field = definitions.get(name)
    const fallback = Object.hasOwn(fieldNames, name) ? fieldNames[name] : name
    return { ...field, name, type: field?.type ?? 'string', desc: field?.desc || fallback }
  })
}

export function sampleValues(fields: PromptVariable[]) {
  return Object.fromEntries(fields.flatMap(field => {
    const value = examples.get(field.name) ?? field.default
    if (value == null) return []
    return [[field.name, typeof value === 'string' ? value : JSON.stringify(value)]]
  }))
}

export function fillText(text: string, values: Record<string, string>) {
  return text.replace(tokens, raw => {
    const key = simple.exec(raw)?.[1]
    return key && Object.hasOwn(values, key) && values[key]?.trim() ? values[key] : raw
  })
}

export function searchIndex(node: PromptNode) {
  return [node.name, node.description, node.node_key, node.source, ...node.tags, ...node.variable_names]
    .join(' ').toLowerCase()
}

export function matches(index: string, query: string) {
  return query.trim().toLowerCase().split(/\s+/).every(term => index.includes(term))
}

// Export the template, never the temporary preview values, source paths or runtime bindings.
export function portablePrompt(key: string, draft: CreateNodePayload) {
  const { name, description, category, tags, variables, output_format, system, user_template } = draft
  return { prompts: [{ id: key, name, description, category, tags, variables, output_format, system, user_template }] }
}

export function readBundle(text: string, local: ReadonlyMap<string, string>) {
  let data
  try { data = JSON.parse(text.trim()) } catch { throw new Error('无法解析 JSON，请检查文件内容。') }
  if (!Array.isArray(data?.prompts) || !data.prompts.length) throw new Error('文件中没有提示词，请使用 PlotPilot 导出的 JSON。')
  // Snapshot only the versions reviewed in this file, even if the library changes later.
  const versions = new Map<string, string>()
  const seen = new Set<string>()
  const prompts: Record<string, unknown>[] = data.prompts
  const entries = prompts.map((item, i) => {
    const key = item?.node_key || item?.id
    if (typeof key !== 'string' || !key.trim() || seen.has(key)) {
      throw new Error('第 ' + (i + 1) + ' 项的标识缺失或重复。')
    }
    if (typeof (item.system ?? '') !== 'string' || typeof (item.user_template ?? '') !== 'string'
      || ![item.system, item.user_template].some(value => typeof value === 'string' && value.trim())) {
      throw new Error('第 ' + (i + 1) + ' 项缺少有效正文。')
    }
    seen.add(key)
    const version = local.get(key)
    if (version !== undefined) versions.set(key, version)
    return { key, name: String(item.name || key), exists: version !== undefined, text: [item.system, item.user_template].filter(Boolean).join('\n\n') }
  })
  return { prompts, entries, conflicts: versions.size, versions: Object.fromEntries(versions) }
}

export function downloadBundle(name: string, data: unknown) {
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = 'PlotPilot-' + name.replace(/[\\/:*?"<>|]/g, '-').slice(0, 80).replace(/[. ]+$/, '') + '.json'
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}

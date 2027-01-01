import type { SquareAsset, MaterialSubmission } from '@/api/cloudSquare'

export const seedKeys = ['work', 'resource', 'stage'] as const
export const openingKeys = [...seedKeys, 'style'] as const
export type OpeningKey = (typeof openingKeys)[number]
export type Opening = Record<OpeningKey, string>
export const emptyOpening = (): Opening => ({ work: '', resource: '', stage: '', style: '' })
export const labels: Opening = {
  work: '作品设定',
  resource: '资源设定',
  stage: '阶段故事',
  style: '正文文风',
}

const axisLabels: Record<string, string> = {
  tense: '时态',
  narrative_distance: '叙事距离',
  diction: '措辞',
  narrative_register: '叙事语域',
  sentence_length: '句长倾向',
  sentence_rhythm: '句子节奏',
  syntax_complexity: '句法复杂度',
  paragraph_pattern: '段落形态',
  paragraph_length: '段落长度',
  paragraph_variation: '段落变化',
  metaphor_density: '意象密度',
  signature_devices: '标志性手法',
  avoid_patterns: '禁用模式',
  sensory_density: '感官密度',
  sensory_focus: '感官焦点',
  dialogue_density: '对话密度',
  dialogue_style: '对话风格',
  emotional_expression: '情感表达',
  emotional_tone: '情感基调',
  humor_temperature: '幽默温度',
  exposition_method: '交代方式',
  pace: '节奏',
  tension: '张力',
  action_density: '动作密度',
}

function styleText(asset: SquareAsset): string {
  if (asset.template_text?.trim()) return asset.template_text.trim()
  // Writer's compiled styles expose named axes rather than a prose template.
  return Object.entries(asset.structured_payload ?? {})
    .flatMap(([key, axis]) => {
      if (!axis || typeof axis !== 'object' || !('target' in axis) || axis.target == null) return []
      const target = typeof axis.target === 'string' ? axis.target : JSON.stringify(axis.target)
      return [(axisLabels[key] || key) + '：' + target]
    })
    .join('\n')
}

export function readMaterial(asset: SquareAsset, key: OpeningKey | 'all'): Partial<Opening> {
  const result: Partial<Opening> = {}
  for (const field of key === 'all' ? seedKeys : ([key] as OpeningKey[])) {
    const doc = (asset.documents ?? asset.slots)?.find(
      (d) => d.key === field && !d.locked && d.filled !== false,
    )
    const text = field === 'style' ? styleText(asset) : (doc?.markdown || doc?.content || '').trim()
    if (!text) throw new Error(labels[field] + '暂无可导入的完整内容，请选择其他资源。')
    if (text.length > (field === 'style' ? 12000 : 24000))
      throw new Error(labels[field] + '过长，请换一份资料。')
    result[field] = text
  }
  return result
}

export function buildSubmission(
  kind: MaterialSubmission['kind'],
  draft: Opening,
  title: string,
  summary: string,
  nonce: string,
): MaterialSubmission {
  const common = { title: title.trim(), summary: summary.trim(), idempotency_key: nonce }
  return kind === 'writing_style'
    ? { ...common, kind, style: draft.style.trim() }
    : { ...common, kind, work: draft.work.trim(), resource: draft.resource.trim(), stage: draft.stage.trim() }
}

import type { GovernanceReportDTO, NarrativeContractDTO } from '../api/governance'

export function contractFields(contract: NarrativeContractDTO) {
  return {
    title_promise: contract.title_promise,
    core_question: contract.core_question,
    anchors: contract.theme_anchors.join('、'),
    forbidden: contract.forbidden_early_payoffs.join('\n'),
  }
}

export type ContractDraft = ReturnType<typeof contractFields>

export function contractPayload(fields: ContractDraft, contract: NarrativeContractDTO) {
  return {
    title_promise: fields.title_promise,
    core_question: fields.core_question,
    theme_anchors: fields.anchors.split(/[、,，\n]/).map(v => v.trim()).filter(Boolean),
    forbidden_early_payoffs: fields.forbidden.split('\n').map(v => v.trim()).filter(Boolean),
    reveal_budget: contract.reveal_budget,
  }
}

const levels: Record<string, string> = { hint: '仅可暗示', partial: '部分揭示', major: '关键揭示', payoff: '兑现承诺' }
const severities: Record<string, string> = { info: '提示', low: '轻微', medium: '需留意', high: '高风险', critical: '严重' }
export const revealLabel = (value: string) => levels[value] ?? '待确认'
export const severityLabel = (value: string) => severities[value] ?? '待复核'
export function assessment(report?: GovernanceReportDTO | null) {
  if (!report) return '尚未评估'
  if (report.should_pause_autopilot) return '需暂停处理'
  return report.issues.length ? severityLabel(report.severity) : '可继续'
}

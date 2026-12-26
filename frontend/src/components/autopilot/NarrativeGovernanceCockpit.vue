<template>
  <section class="ng-cockpit" aria-label="剧情检查">
    <div class="ng-summary">
      <strong>{{ state ? assessment(state.latest_report) : failed ? '读取失败' : '读取中…' }}</strong>
      <span v-if="state?.latest_report">承诺命中率 {{ Math.round(state.latest_report.promise_hit_rate * 100) }}%</span>
      <span v-if="budget">第 {{ budget.chapter_number }} 章 · {{ revealLabel(budget.allowed_reveal_level) }} · 最多新增 {{ budget.max_new_storylines }} 条故事线</span>
      <n-button size="small" quaternary :loading="loading" :disabled="saving" @click="refreshContract">
        <Refresh :size="15" /> 刷新
      </n-button>
    </div>
    <n-alert v-if="failed" type="warning">未能获取最新检查结果，请重试。{{ state ? '当前显示上次读取的内容。' : '' }}</n-alert>
    <div v-if="state && fields" class="ng-grid">
      <article class="ng-panel ng-contract">
        <div class="ng-panel__head">
          <h3>叙事契约</h3>
          <span v-if="dirty" role="status">未保存</span>
          <n-button text type="primary" @click="openSettingsPanel('bible')">作品设定 <ArrowUpRight /></n-button>
        </div>
        <label v-for="field in form" :key="field.key">
          {{ field.label }}
          <n-input
            :value="fields[field.key]"
            :type="field.multiline ? 'textarea' : 'text'"
            :autosize="field.multiline ? { minRows: 3, maxRows: 10 } : false"
            :placeholder="field.hint"
            :disabled="saving"
            @update:value="change(field.key, $event)"
          />
        </label>
        <div class="ng-actions">
          <n-popconfirm v-if="dirty" @positive-click="discard">
            <template #trigger><n-button size="small" quaternary :disabled="saving">放弃修改</n-button></template>
            恢复到上次保存的契约？
          </n-popconfirm>
          <n-button type="primary" :disabled="!dirty" :loading="saving" @click="save">
            <SaveDraft :size="16" /> 保存契约
          </n-button>
        </div>
      </article>
      <aside v-if="state.latest_report" class="ng-panel ng-report">
        <div class="ng-panel__head">
          <h3>第 {{ state.latest_report.chapter_number }} 章检查报告</h3>
          <span v-if="state.latest_report.review_status === 'accepted'">已接受</span>
          <n-button v-else-if="state.latest_report.issues.length" size="small" :loading="accepting" @click="acceptReport">
            接受建议
          </n-button>
        </div>
        <div class="ng-list">
          <div v-for="issue in state.latest_report.issues" :key="issue.code + issue.title" class="ng-issue">
            <span :class="['ng-severity', `ng-severity--${issue.severity}`]">{{ severityLabel(issue.severity) }}</span>
            <strong>{{ issue.title }}</strong>
            <p>{{ issue.detail }}</p>
            <small>{{ issue.suggestion }}</small>
          </div>
          <p v-if="state.latest_report.issues.length === 0" class="ng-empty">本次检查没有发现剧情问题。</p>
        </div>
      </aside>
      <article v-if="state.canonical_storylines.length" class="ng-panel">
        <div class="ng-panel__head">
          <h3>已确认的故事线</h3>
          <span>{{ state.canonical_storylines.length }}</span>
        </div>
        <div class="ng-list">
          <div v-for="line in state.canonical_storylines" :key="line.canonical_id" class="ng-line">
            <strong>{{ line.title }}</strong>
            <p>{{ line.goal || line.conflict || '等待章后事件归并' }}</p>
            <div class="ng-tags">
              <span v-for="tag in line.promise_tags" :key="tag">{{ tag }}</span>
              <span v-if="line.aliases.length">别名 {{ line.aliases.length }}</span>
            </div>
          </div>
        </div>
      </article>

      <article v-if="state.open_debts.length" class="ng-panel">
        <div class="ng-panel__head">
          <h3>待兑现事项</h3>
          <span>{{ state.open_debts.length }}</span>
        </div>
        <div class="ng-list">
          <div v-for="debt in state.open_debts" :key="debtKey(debt)" class="ng-debt">
            <strong>{{ debtTitle(debt) }}</strong>
            <p>{{ debtDetail(debt) }}</p>
          </div>
        </div>
      </article>

    </div>
    <p v-if="state && !state.latest_report && !state.canonical_storylines.length && !state.open_debts.length" class="ng-empty">
      章节分析完成后，这里会显示已确认的故事线、待兑现事项和检查报告。
    </p>
  </section>
</template>

<script setup lang="ts">
import { ArrowUpRight, Refresh, SaveDraft } from '@/components/icons'
import { computed, ref } from 'vue'
import { useMessage } from 'naive-ui'
import { applyGovernanceReviewAction } from '@/api/governance'
import { useWorkbenchResources } from '@/composables/useWorkbenchResources'
import { assessment, revealLabel, severityLabel } from '@/domain/narrativeContract'
import { openSettingsPanel } from '@/workbench/deskEvents'

const props = defineProps<{ novelId: string }>()
const { governance, contract } = useWorkbenchResources()
const { data: state, loading, failed } = governance
const { fields, dirty, saving, change, discard, refreshContract, save } = contract
const budget = computed(() => state.value?.chapter_budget_preview)
const form = [
  { key: 'title_promise', label: '书名承诺', hint: '书名让读者期待什么？', multiline: false },
  { key: 'core_question', label: '核心问题', hint: '故事最终要回答的问题', multiline: true },
  { key: 'anchors', label: '主题锚点', hint: '用顿号分隔多个主题', multiline: false },
  { key: 'forbidden', label: '不可提前兑现', hint: '每行写一项需要保留的悬念', multiline: true },
] as const

void governance.ensure()

const message = useMessage()
const accepting = ref(false)
async function acceptReport() {
  const report = state.value?.latest_report
  if (!report || accepting.value) return
  accepting.value = true
  try {
    await applyGovernanceReviewAction(props.novelId, { report_id: report.report_id, action: 'accepted' })
    await governance.reload()
    message.success('已接受检查建议')
  } catch {
    message.error('未能接受建议，请重试')
  } finally {
    accepting.value = false
  }
}

function debtKey(debt: Record<string, unknown>): string {
  return String(debt.debt_id ?? debt.id ?? debt.title ?? JSON.stringify(debt).slice(0, 40))
}

function debtTitle(debt: Record<string, unknown>): string {
  return String(debt.title ?? debt.debt_type ?? debt.summary ?? '未命名事项')
}

function debtDetail(debt: Record<string, unknown>): string {
  return String(debt.description ?? debt.evidence ?? debt.status ?? '')
}
</script>

<style scoped>
.ng-cockpit {
  container-type: inline-size;
  padding: 16px clamp(12px, 3cqw, 36px) 28px;
  overflow-y: auto;
  color: var(--app-text-primary);
}
.ng-summary, .ng-panel__head, .ng-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
}
.ng-summary, .ng-empty, .ng-list p, .ng-panel__head > span, .ng-tags {
  color: var(--app-text-secondary);
  font-size: var(--font-size-label);
  line-height: var(--line-height-body);
}
.ng-summary { margin-bottom: 12px; }
.ng-summary strong {
  color: var(--color-brand);
  padding: 3px 10px;
  background: var(--pp-selected);
  border-radius: 6px;
}
.ng-summary .n-button, .ng-panel__head .n-button { margin-left: auto; }
.ng-grid { display: grid; align-items: start; gap: 16px; }
.ng-panel {
  min-width: 0;
  padding: clamp(14px, 2cqw, 24px);
  border-radius: 12px;
  background: var(--app-surface);
  border: 1px solid var(--app-border);
}
.ng-panel__head { margin-bottom: 16px; }
.ng-panel__head h3 { font-size: var(--font-size-section); margin: 0; }
.ng-contract { display: grid; gap: 16px; }
.ng-contract .ng-panel__head { margin: 0; }
.ng-contract label { display: grid; gap: 6px; font-weight: var(--font-weight-medium); min-width: 0; }
.ng-contract :deep(.n-input) { font-weight: var(--font-weight-body); }
.ng-actions { justify-content: flex-end; }
.ng-list > div { border-top: 1px solid var(--app-border); padding: 12px 0; overflow-wrap: anywhere; }
.ng-list p { margin: 4px 0; }
.ng-tags span, .ng-severity { margin-right: 8px; color: var(--color-brand); }
.ng-severity--critical, .ng-severity--high { color: var(--color-danger); }
@container (min-width: 760px) {
  .ng-grid { grid-template-columns: 1fr 1fr; }
  .ng-contract { grid-row: span 3; }
  .ng-contract:only-child { grid-column: 1 / -1; grid-template-columns: 1fr 1fr; }
  .ng-contract:only-child > :is(.ng-panel__head, .ng-actions) { grid-column: 1 / -1; }
  .ng-contract:only-child label:nth-of-type(2) { grid-row: 3; }
}
</style>

<template>
  <div class="detail-panel" v-if="!loading">
    <!-- 节点元信息 -->
    <div class="meta-section">
      <div class="meta-row">
        <n-tag :type="nodeDetail?.is_builtin ? 'info' : 'success'" size="small" :bordered="false">
          {{ nodeDetail?.is_builtin ? '内置' : '自定义' }}
        </n-tag>
        <n-tag v-if="nodeDetail?.output_format === 'json'" type="success" size="small" :bordered="false">JSON</n-tag>
        <span class="version-info">共 {{ nodeDetail?.version_count || 0 }} 个版本</span>
      </div>
      <p class="meta-tip">
        <span class="meta-tip-icon" aria-hidden="true"><PpPencil /></span>
        内置与自定义提示词<strong>均可直接修改</strong>；点「保存为新版本」写入数据库，历史保留在「版本历史」中，可随时回滚。
      </p>
      <p class="desc-text">{{ nodeDetail?.description || '（无描述）' }}</p>
      <div class="source-line" v-if="nodeDetail?.source">
        <span class="source-icon">S</span>
        <code>{{ nodeDetail.source }}</code>
      </div>
      <div class="dag-linkage" v-if="dagBindingLabels.length">
        <span class="dag-linkage-label">DAG</span>
        <n-tag
          v-for="item in dagBindingLabels"
          :key="item"
          size="tiny"
          type="success"
          :bordered="false"
        >
          {{ item }}
        </n-tag>
      </div>
    </div>

    <!-- Tabs: 编辑内容（默认） / 版本历史 -->
    <n-tabs
      v-model:value="activeTab"
      type="segment"
      animated
      size="medium"
      class="detail-tabs"
    >

      <!-- 编辑内容：变量 + 正文编辑（合并原「详情」只读与「编辑」） -->
      <n-tab-pane name="content" tab="编辑内容">
        <div class="tab-content edit-tab">
          <!-- 变量列表 -->
          <div class="section-block" v-if="variables.length">
            <h4 class="section-title">模板变量</h4>
            <div class="var-table">
              <div class="var-row var-header">
                <span class="col-name">变量名</span>
                <span class="col-type">类型</span>
                <span class="col-desc">说明</span>
                <span class="col-req">必填</span>
              </div>
              <div class="var-row" v-for="v in variables" :key="v.name">
                <span class="col-name"><code>{{ '{' }}{{ v.name }}{{ '}' }}</code></span>
                <span class="col-type">{{ v.type }}</span>
                <span class="col-desc">{{ v.desc || '-' }}</span>
                <span class="col-req">
                  <n-tag v-if="v.required" size="tiny" type="error" :bordered="false">必填</n-tag>
                  <span v-else class="optional-text">可选</span>
                </span>
              </div>
            </div>
          </div>

          <div class="section-block" v-if="nodeDetail?.tags?.length">
            <h4 class="section-title">标签</h4>
            <div class="tags-list">
              <n-tag v-for="tag in nodeDetail.tags" :key="tag" :bordered="false">{{ tag }}</n-tag>
            </div>
          </div>

          <div class="section-block" v-if="nodeDetail?.contract_module">
            <h4 class="section-title">Pydantic 合约</h4>
            <code class="contract-code">{{ nodeDetail.contract_module }}:{{ nodeDetail.contract_model }}</code>
          </div>

          <n-form label-placement="top" size="small" class="edit-form">
            <n-form-item label="本次修改说明（选填，便于在历史中辨认）">
              <n-input
                v-model:value="editForm.change_summary"
                placeholder="例如：收紧 JSON 输出约束、调整章节长度说明…"
                maxlength="100"
                show-count
              />
            </n-form-item>
            <n-form-item>
              <template #label>
                <span class="form-label-with-hint">
                  System 提示词
                  <span class="label-hint">角色与规则，一般较长</span>
                </span>
              </template>
              <n-input
                v-model:value="editForm.system"
                type="textarea"
                :autosize="{ minRows: 10, maxRows: 28 }"
                placeholder="在此直接编辑 System 内容…"
                class="mono-input"
              />
            </n-form-item>
            <n-form-item>
              <template #label>
                <span class="form-label-with-hint">
                  User 模板
                  <span class="label-hint">与变量列表一致，半角花括号包裹名称</span>
                </span>
              </template>
              <n-input
                v-model:value="editForm.user_template"
                type="textarea"
                :autosize="{ minRows: 5, maxRows: 20 }"
                placeholder="在此编辑 User 模板…"
                class="mono-input"
              />
            </n-form-item>
          </n-form>

          <div class="edit-sticky-bar">
            <div class="edit-sticky-hint">
              修改后请点击保存；「恢复当前版本」会丢弃未保存的编辑。
            </div>
            <div class="edit-sticky-actions">
              <n-button secondary @click="resetEditForm">恢复当前版本</n-button>
              <n-button type="primary" @click="handleSave" :loading="saving">
                保存为新版本
              </n-button>
            </div>
          </div>
        </div>
      </n-tab-pane>

      <!-- 版本时间线 -->
      <n-tab-pane name="versions" tab="版本历史 ({{ versions.length }})">
        <div class="tab-content versions-tab">
          <div class="timeline" v-if="versions.length">
            <div
              v-for="(ver, idx) in versions"
              :key="ver.id"
              class="timeline-item"
              :class="{ 'is-current': idx === 0, 'is-user': ver.created_by === 'user' }"
            >
              <div class="timeline-dot"></div>
              <div class="timeline-content">
                <div class="timeline-header">
                  <strong>v{{ ver.version_number }}</strong>
                  <n-tag :type="ver.created_by === 'user' ? 'warning' : 'default'" size="tiny" :bordered="false">
                    {{ ver.created_by === 'user' ? '用户修改' : '系统' }}
                  </n-tag>
                  <span class="timeline-time">{{ formatTime(ver.created_at) }}</span>
                </div>
                <p class="timeline-summary">{{ ver.change_summary || '无摘要' }}</p>
                <div class="timeline-preview">
                  <div class="preview-item">
                    <span class="preview-label">System:</span>
                    <span class="preview-text">{{ ver.system_preview.slice(0, 120) }}{{ ver.system_preview.length > 120 ? '...' : '' }}</span>
                  </div>
                </div>
                <div class="timeline-actions" v-if="idx > 0">
                  <n-button size="tiny" secondary type="warning" @click="handleRollback(ver)">回滚到此版本</n-button>
                  <n-button size="tiny" quaternary @click="showVersionDetail(ver)">查看完整内容</n-button>
                </div>
              </div>
            </div>
          </div>
          <n-empty v-else description="暂无版本历史" />
        </div>
      </n-tab-pane>

    </n-tabs>

    <!-- 版本详情弹窗 -->
    <n-modal
      v-model:show="showVerDetailModal"
      preset="card"
      :title="`v${selectedVersion?.version_number} 完整内容`"
      style="max-width: 640px"
    >
      <div v-if="selectedVersion" class="version-detail-modal">
        <div class="vd-section">
          <h5>System 提示词</h5>
          <pre class="code-block">{{ selectedVersionFull?.system_prompt || '加载中...' }}</pre>
        </div>
        <div class="vd-section">
          <h5>User 模板</h5>
          <pre class="code-block">{{ selectedVersionFull?.user_template || '加载中...' }}</pre>
        </div>
      </div>
    </n-modal>
  </div>

  <!-- 加载状态 -->
  <div v-else class="loading-wrap">
    <n-spin size="medium">加载中...</n-spin>
  </div>
</template>

<script setup lang="ts">
import { Pencil as PpPencil } from '@/components/icons'
import { ref, computed, watch, onMounted } from 'vue'
import {
  NTag, NTabs, NTabPane, NInput, NForm, NFormItem,
  NButton, NAlert, NEmpty, NModal, NSpin, useMessage,
} from 'naive-ui'
import {
  promptPlazaApi,
  type PromptNodeDetail,
  type PromptVersion,
  type PromptVariable,
  type PromptVersionDetail,
} from '../../../api/llmControl'
import { usePromptPlazaBridge } from '@/stores/promptPlazaBridge'
import { formatApiError } from '../../../utils/apiError'

const props = defineProps<{
  nodeKey: string
}>()

const emit = defineEmits<{
  updated: []
  close: []
}>()

const message = useMessage()
/** 默认打开「编辑内容」，避免用户误以为只读 */
const activeTab = ref<'content' | 'versions'>('content')
const loading = ref(true)
const saving = ref(false)
const nodeDetail = ref<PromptNodeDetail | null>(null)
const versions = ref<PromptVersion[]>([])

// 编辑表单
const editForm = ref({
  change_summary: '',
  system: '',
  user_template: '',
})

// 版本详情弹窗
const showVerDetailModal = ref(false)
const selectedVersion = ref<PromptVersion | null>(null)
const selectedVersionFull = ref<PromptVersionDetail | null>(null)

// ---- 计算属性 ----

const variables = computed<PromptVariable[]>(() => nodeDetail.value?.variables || [])
const dagBindingLabels = computed(() => {
  const canvas = nodeDetail.value?.dag_bindings || []
  if (canvas.length) {
    return canvas.map(b => `${b.node_id} · ${b.prompt_mode || 'cpms'}`)
  }
  return (nodeDetail.value?.dag_registry_bindings || []).map(b => `${b.node_type} · ${b.prompt_mode || 'cpms'}`)
})

// ---- 方法 ----

async function loadDetail() {
  loading.value = true
  try {
    const [detailRes, verRes] = await Promise.all([
      promptPlazaApi.getNodeDetail(props.nodeKey),
      promptPlazaApi.getNodeVersions(props.nodeKey),
    ])
    nodeDetail.value = detailRes as unknown as PromptNodeDetail
    versions.value = verRes as unknown as PromptVersion[]
    resetEditForm()
  } catch (e) {
    console.error('加载节点详情失败:', e)
    message.error('加载失败')
  } finally {
    loading.value = false
  }
}

function resetEditForm() {
  if (!nodeDetail.value) return
  editForm.value = {
    change_summary: '',
    system: nodeDetail.value.system || '',
    user_template: nodeDetail.value.user_template || '',
  }
}

async function handleSave() {
  if (!props.nodeKey) return
  saving.value = true
  try {
    const res = await promptPlazaApi.updateNode(props.nodeKey, {
      system: editForm.value.system,
      user_template: editForm.value.user_template,
      change_summary: editForm.value.change_summary || undefined,
    })
    message.success((res as any).message || '保存成功')
    emit('updated')
    await loadDetail()
  } catch (e: unknown) {
    message.error(formatApiError(e, '保存失败'))
  } finally {
    saving.value = false
  }
}

async function handleRollback(ver: PromptVersion) {
  if (!props.nodeKey) return
  try {
    const res = await promptPlazaApi.rollbackNode(props.nodeKey, ver.id)
    message.success((res as any).message || `已回滚到 v${ver.version_number}`)
    emit('updated')
    await loadDetail()
  } catch (e: unknown) {
    message.error(formatApiError(e, '回滚失败'))
  }
}

async function showVersionDetail(ver: PromptVersion) {
  selectedVersion.value = ver
  selectedVersionFull.value = null
  showVerDetailModal.value = true
  try {
    const res = await promptPlazaApi.getVersionDetail(ver.id)
    selectedVersionFull.value = res as unknown as PromptVersionDetail
  } catch (e) {
    console.error('加载版本详情失败:', e)
  }
}

function formatTime(timeStr: string): string {
  if (!timeStr) return ''
  try {
    const d = new Date(timeStr)
    return `${d.getMonth() + 1}/${d.getDate()} ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
  } catch {
    return timeStr.slice(0, 16)
  }
}

// 监听 nodeKey 变化重新加载
watch(() => props.nodeKey, () => {
  activeTab.value = 'content'
  loadDetail()
})

onMounted(() => { loadDetail() })
</script>

<style scoped>
/* ═══════════════════════════════════════════════════
   详情面板 — 统一主题风格
   ═══════════════════════════════════════════════════ */
.detail-panel {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 6px 2px;
}

.detail-tabs {
  margin-top: 2px;
}
.detail-tabs :deep(.n-tabs-nav) {
  justify-content: center;
}

.edit-form {
  padding-bottom: 8px;
}
.form-label-with-hint {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 8px;
}
.label-hint {
  font-size: var(--font-size-caption);
  font-weight: var(--font-weight-body);
  color: var(--app-text-muted);
}
.mono-input :deep(textarea) {
  font-family: var(--font-mono);
  font-size: var(--font-size-label);
  line-height: var(--line-height-ui);
}

.edit-sticky-bar {
  position: sticky;
  bottom: 0;
  z-index: 3;
  margin-top: 16px;
  padding: 12px 14px;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  background: color-mix(in srgb, var(--app-surface) 92%, transparent);
  backdrop-filter: blur(8px);
  border: 1px solid var(--app-border);
  border-radius: var(--app-radius-md);
  box-shadow: 0 -4px 18px rgba(0, 0, 0, 0.06);
}
.edit-sticky-hint {
  font-size: var(--font-size-caption);
  color: var(--app-text-muted);
  max-width: min(100%, 360px);
  line-height: var(--line-height-title);
}
.edit-sticky-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-left: auto;
}

/* ---- 元信息 ---- */
.meta-section {
  padding: 14px 16px;
  background: var(--app-surface-subtle);
  border-radius: var(--app-radius-md);
  border: 1px solid var(--app-border);
}
.meta-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}
.version-info {
  font-size: var(--font-size-caption);
  color: var(--app-text-muted);
  margin-left: auto;
  font-weight: var(--font-weight-medium);
}
.meta-tip {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin: 0 0 10px;
  padding: 10px 12px;
  font-size: var(--font-size-label);
  line-height: var(--line-height-ui);
  color: var(--app-text-secondary);
  background: var(--color-brand-light);
  border: 1px solid var(--color-brand-border);
  border-radius: var(--app-radius-md);
}
.meta-tip strong {
  color: var(--app-text-primary);
  font-weight: var(--font-weight-strong);
}
.meta-tip-icon {
  flex-shrink: 0;
  width: 22px;
  height: 22px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 6px;
  background: var(--app-surface);
  color: var(--color-brand);
  font-size: var(--font-size-label);
  font-weight: var(--font-weight-strong);
  border: 1px solid var(--app-border);
}
.desc-text {
  font-size: var(--font-size-label);
  color: var(--app-text-secondary);
  line-height: var(--line-height-ui);
  margin: 0 0 8px;
}
.source-line {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: var(--font-size-caption);
  color: var(--app-text-muted);
}
.source-icon {
  width: 17px;
  height: 17px;
  border-radius: 4px;
  background: var(--color-brand-light);
  color: var(--color-brand);
  font-size: var(--font-size-caption);
  font-weight: var(--font-weight-strong);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.source-line code {
  background: var(--app-surface-subtle);
  padding: 2px 7px;
  border-radius: 4px;
  font-size: var(--font-size-caption);
  font-family: var(--font-mono);
  border: 1px solid var(--app-border);
}
.dag-linkage {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  margin-top: 8px;
}
.dag-linkage-label {
  font-size: var(--font-size-caption);
  font-weight: var(--font-weight-strong);
  color: var(--app-text-muted);
}

/* ---- 区块 ---- */
.section-block {
  margin-bottom: 20px;
}
.section-title {
  font-size: var(--font-size-label);
  font-weight: var(--font-weight-strong);
  margin: 0 0 10px;
  color: var(--app-text-primary);
  letter-spacing: normal;
  display: flex;
  align-items: center;
  gap: 6px;
}
.section-title::before {
  content: '';
  width: 3px;
  height: 14px;
  border-radius: 2px;
  background: var(--color-brand);
  flex-shrink: 0;
}
.section-title-system::before {
  background: var(--color-brand);
}
.section-title-user::before {
  background: var(--color-success, #10b981);
}

/* ---- 变量表格 ---- */
.var-table {
  border: 1px solid var(--app-border);
  border-radius: var(--app-radius-sm);
  overflow: hidden;
}
.var-row {
  display: grid;
  grid-template-columns: 140px 70px 1fr 50px;
  align-items: center;
  padding: 8px 12px;
  font-size: var(--font-size-label);
  border-bottom: 1px solid var(--app-border);
  transition: background 0.15s ease;
}
.var-row:hover:not(.var-header) {
  background: var(--color-brand-light);
}
.var-row:last-child {
  border-bottom: none;
}
.var-header {
  background: var(--app-surface-subtle);
  font-weight: var(--font-weight-strong);
  font-size: var(--font-size-label);
  color: var(--app-text-muted);
  text-transform: uppercase;
  letter-spacing: var(--tracking-label);
}
.col-name code {
  font-size: var(--font-size-caption);
  background: linear-gradient(135deg, rgba(79, 70, 229, 0.08), rgba(139, 92, 246, 0.06));
  padding: 2px 6px;
  border-radius: 4px;
  color: var(--color-brand);
  font-family: var(--font-mono);
  border: 1px solid var(--color-brand-border);
}
.col-type {
  color: var(--app-text-muted);
  font-family: var(--font-mono);
  font-size: var(--font-size-caption);
}
.col-desc {
  color: var(--app-text-secondary);
  font-size: var(--font-size-label);
}
.optional-text {
  font-size: var(--font-size-caption);
  color: var(--app-text-muted);
  opacity: 0.65;
}

/* ---- 代码块（适应主题）---- */
.code-block {
  background: var(--app-surface-subtle);
  color: var(--app-text-primary);
  padding: 16px 18px;
  border-radius: var(--app-radius-md);
  font-size: var(--font-size-label);
  line-height: var(--line-height-body);
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 380px;
  overflow-y: auto;
  font-family: var(--font-mono);
  margin: 0;
  border: 1px solid var(--app-border);
  box-shadow: inset 0 1px 3px rgba(0, 0, 0, 0.04);
}
.code-block::-webkit-scrollbar {
  width: 5px;
}
.code-block::-webkit-scrollbar-thumb {
  background: var(--app-border-strong);
  border-radius: 3px;
}
.system-code {
  border-left: 3px solid var(--color-brand);
}
.user-code {
  border-left: 3px solid var(--color-success, #10b981);
}

/* ---- 标签 ---- */
.tags-list {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

/* ---- 合约 ---- */
.contract-code {
  background: var(--color-gold-dim);
  color: var(--color-gold);
  padding: 5px 12px;
  border-radius: var(--app-radius-sm);
  font-size: var(--font-size-caption);
  font-family: var(--font-mono);
  display: inline-block;
  border: 1px solid var(--color-gold-border);
}

/* ---- 时间线 ---- */
.timeline {
  position: relative;
  padding-left: 26px;
}
.timeline::before {
  content: '';
  position: absolute;
  left: 8px;
  top: 10px;
  bottom: 10px;
  width: 2px;
  background: var(--app-border-strong);
  border-radius: 1px;
}
.timeline-item {
  position: relative;
  padding-bottom: 22px;
}
.timeline-dot {
  position: absolute;
  left: -23px;
  top: 5px;
  width: 12px;
  height: 12px;
  border-radius: 50%;
  background: var(--app-surface);
  border: 2px solid var(--app-border-strong);
  box-shadow: 0 0 0 3px var(--app-surface-subtle);
  z-index: 1;
  transition: all 0.25s ease;
}
.timeline-item.is-current .timeline-dot {
  background: var(--color-brand);
  border-color: var(--color-brand);
  box-shadow: 0 0 0 4px var(--color-brand-light), 0 0 12px var(--color-brand-light);
}
.timeline-item.is-user .timeline-dot {
  background: var(--color-warning);
  border-color: var(--color-warning);
  box-shadow: 0 0 0 4px var(--color-warning-light), 0 0 12px var(--color-warning-light);
}
.timeline-content {
  background: var(--app-surface-subtle);
  border-radius: var(--app-radius-md);
  padding: 14px 16px;
  border: 1px solid var(--app-border);
  transition: all 0.2s ease;
}
.timeline-content:hover {
  border-color: var(--app-border-strong);
  box-shadow: var(--app-shadow-sm);
}
.timeline-item.is-current .timeline-content {
  border-color: var(--color-brand);
  background: linear-gradient(135deg, var(--color-brand-light), transparent 60%);
}
.timeline-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}
.timeline-header strong {
  font-size: var(--font-size-body);
  color: var(--app-text-primary);
}
.timeline-time {
  font-size: var(--font-size-caption);
  color: var(--app-text-muted);
  margin-left: auto;
}
.timeline-summary {
  font-size: var(--font-size-label);
  color: var(--app-text-secondary);
  margin: 0 0 10px;
  line-height: var(--line-height-title);
}
.timeline-preview {
  background: var(--app-surface);
  border-radius: var(--app-radius-sm);
  padding: 10px 12px;
  margin-bottom: 10px;
  border: 1px solid var(--app-border);
}
.preview-item {
  display: flex;
  gap: 8px;
  font-size: var(--font-size-label);
}
.preview-label {
  color: var(--app-text-muted);
  white-space: nowrap;
  font-weight: var(--font-weight-strong);
  text-transform: uppercase;
  font-size: var(--font-size-label);
  letter-spacing: var(--tracking-wide);
}
.preview-text {
  color: var(--app-text-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.timeline-actions {
  display: flex;
  gap: 6px;
}

/* ---- 版本详情弹窗 ---- */
.version-detail-modal .vd-section {
  margin-bottom: 16px;
}
.version-detail-modal h5 {
  font-size: var(--font-size-label);
  font-weight: var(--font-weight-strong);
  margin: 0 0 8px;
  color: var(--app-text-primary);
}

/* ---- 加载 ---- */
.loading-wrap {
  display: flex;
  justify-content: center;
  align-items: center;
  padding: 48px 20px;
}
</style>

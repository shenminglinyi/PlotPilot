<template>
  <div>
    <button v-if="appearance === 'sidebar'" type="button" class="pp-nav" aria-label="AI 控制台" title="AI 控制台"  @click="openPanel">
      <Pilot /><span>AI 控制台</span>
    </button>
    <teleport to="body">
      <n-modal
        v-model:show="showPanel"
        @after-leave="emit('closed')"
        preset="card"
        title=""
        :style="aiConsoleModalStyle"
        :bordered="true"
        :segmented="{ content: true }"
        :content-style="{ overflowY: 'auto', minHeight: '0', padding: '18px' }"
        :mask-closable="true"
        :close-on-esc="true"
      >
        <template #header>
          <div class="ai-console-modal-header">
            <span class="modal-header-title">AI 控制台</span>
            <div class="drawer-tab-switch" role="group" aria-label="模型类型">
              <button type="button" :aria-pressed="drawerTab === 'llm'" @click="drawerTab = 'llm'">LLM 设置</button>
              <button type="button" :aria-pressed="drawerTab === 'embedding'" @click="drawerTab = 'embedding'">嵌入模型</button>
            </div>
          </div>
        </template>

        <LLMControlPanel v-show="drawerTab === 'llm'" />
        <div v-show="drawerTab === 'embedding'" class="embedding-config-section">
          <n-alert type="warning" class="embedding-tip">
            每本书的向量索引与嵌入模型绑定，更换模型后需要重建索引。
          </n-alert>
          <div v-if="embeddingLoading" style="display: flex; justify-content: center; padding: 32px 0">
            <n-spin size="medium" />
          </div>

          <template v-else>
            <!-- 本地 / 云端 切换 -->
            <div class="embedding-mode-switch">
              <span class="emb-mode-label" :class="{ active: embeddingForm.mode === 'local' }">本地模型</span>
              <n-switch
                :value="embeddingForm.mode === 'openai'"
                @update:value="embeddingForm.mode = $event ? 'openai' : 'local'"
              />
              <span class="emb-mode-label" :class="{ active: embeddingForm.mode === 'openai' }">兼容接口</span>
            </div>

            <!-- Local mode -->
            <div v-if="embeddingForm.mode === 'local'" class="emb-local-info">
              <div class="emb-local-card">
                <div class="emb-local-name">BAAI/bge-small-zh-v1.5</div>
                <div class="emb-local-desc">本地中文嵌入模型，无需网络连接</div>
              </div>

              <!-- ═══ 扩展包安装状态 & 操作 ═══ -->
              <div class="ext-install-section">
                <!-- 未安装 / 检测中 -->
                <template v-if="extensionsStatus && !extensionsStatus.all_installed">
                  <n-alert type="warning" :show-icon="true" class="mb-3">
                    <template #header><PpWarning /> 缺少本地 AI 扩展包</template>
                    本地向量检索需要 faiss / numpy / sentence-transformers 等依赖。
                    请点击下方按钮一键安装（约 2GB，需要 5~20 分钟）。
                  </n-alert>
                  <div class="ext-install-actions">
                    <n-button
                      type="warning"
                      :loading="extensionsInstalling"
                      :disabled="extensionsInstalling"
                      @click="startInstallExtensions"
                    >
                      {{ extensionsInstalling ? '正在安装...' : '下载并安装扩展包' }}
                    </n-button>
                    <n-button
                      v-if="extensionsInstalling"
                      size="small"
                      secondary
                      @click="cancelInstallExtensions"
                    >
                      取消
                    </n-button>
                  </div>
                </template>

                <!-- 已安装 -->
                <template v-else-if="extensionsStatus && extensionsStatus.all_installed">
                  <n-alert type="success" :show-icon="false" class="mb-3">
                    ✅ 本地 AI 扩展包已安装完毕（faiss · numpy · sentence-transformers）
                  </n-alert>
                </template>

                <!-- 安装进度面板 -->
                <div v-if="extensionsInstalling" class="ext-install-progress">
                  <n-progress
                    type="line"
                    :percentage="extensionsInstallPercent"
                    :status="extensionsInstallPercent >= 100 ? 'success' : 'default'"
                    :show-indicator="true"
                  />
                  <div class="ext-install-log">
                    <div
                      v-for="(log, idx) in extensionsInstallLog"
                      :key="idx"
                      class="ext-log-line"
                    >{{ log }}</div>
                    <div v-if="extensionsInstalling && extensionsInstallLog.length === 0" class="ext-log-line ext-log-dim">
                      正在连接服务器...
                    </div>
                  </div>
                </div>

                <!-- 安装完成后的日志 -->
                <div v-if="!extensionsInstalling && extensionsInstallLog.length > 0" class="ext-install-progress">
                  <div class="ext-install-log">
                    <div
                      v-for="(log, idx) in extensionsInstallLog.slice(-8)"
                      :key="idx"
                      class="ext-log-line"
                    >{{ log }}</div>
                  </div>
                </div>

                <n-form label-placement="left" label-width="100" style="margin-top: 14px">
                  <n-form-item label="模型路径">
                    <n-input v-model:value="embeddingForm.model_path" placeholder="BAAI/bge-small-zh-v1.5" />
                  </n-form-item>
                  <n-form-item label="GPU 加速">
                    <n-switch v-model:value="embeddingForm.use_gpu" />
                  </n-form-item>
                </n-form>
              </div>
            </div>

            <!-- Cloud mode -->
            <div v-else class="emb-cloud-form">
              <p>LM Studio 可填 http://127.0.0.1:1234/v1，本机未开启认证时可留空密钥。测试仅发送三条示例文本。</p>
              <n-form label-placement="left" label-width="100">
                <n-form-item label="API Key">
                  <n-input
                    v-model:value="embeddingForm.api_key"
                    type="password"
                    show-password-on="click"
                    placeholder="sk-..."
                  />
                </n-form-item>
                <n-form-item label="Base URL">
                  <n-input
                    :value="embeddingForm.base_url" @update:value="changeEndpoint"
                    placeholder="https://api.openai.com/v1"
                  />
                </n-form-item>
                <n-form-item label="模型">
                  <div class="model-row">
                    <n-select
                      v-model:value="embeddingForm.model"
                      filterable
                      tag
                      :options="embeddingModelOptions"
                      placeholder="选择或输入模型名称"
                      style="flex: 1"
                    />
                    <n-button
                      size="small"
                      :loading="fetchingEmbeddingModels"
                      :disabled="!canConnect"
                      @click="handleFetchEmbeddingModels"
                    >
                      获取列表
                    </n-button>
                  </div>
                </n-form-item>
              </n-form>
            </div>

            <n-alert v-if="notice" :type="notice.type">{{ notice.text }}</n-alert>
            <div style="display: flex; gap: 12px; justify-content: flex-end; margin-top: 16px">
              <n-button v-if="embeddingForm.mode === 'openai'" :loading="testing"
                :disabled="!canConnect || !embeddingForm.model.trim()" @click="testEmbedding">
                测试连接
              </n-button>
              <n-button
                type="primary"
                :loading="embeddingSaving"
                @click="handleSaveEmbedding"
              >
                保存嵌入配置
              </n-button>
            </div>
          </template>
        </div>
      </n-modal>

    </teleport>
  </div>
</template>

<script setup lang="ts">
import { Warning as PpWarning } from '@/components/icons'
import { Pilot } from '@/components/icons'
const emit = defineEmits<{ closed: [] }>()
defineExpose({ open: openPanel })
import { isLocalGateway } from '../workbench/llmProfiles'
import { computed, ref, watch } from 'vue'
import { NModal, NButton, NSwitch, NForm, NFormItem, NInput, NSelect, NSpin, NAlert, NProgress } from 'naive-ui'
import { settingsApi, type EmbeddingConfig, type ExtensionsStatus, type InstallEvent } from '../../api/settings'
import LLMControlPanel from '../workbench/LLMControlPanel.vue'

type Appearance = 'sidebar' | 'topbar'
type DrawerTab = 'embedding' | 'llm'

withDefaults(defineProps<{
  appearance?: Appearance
}>(), {
  appearance: 'sidebar',
})

const showPanel = ref(false)
const drawerTab = ref<DrawerTab>('llm')
const aiConsoleModalStyle = {
  width: 'min(96vw, 1060px)',
  maxHeight: '92vh',
} as const



// ── Embedding state ────────────────────────────────────────
const embeddingLoading = ref(false)
const embeddingSaving = ref(false)
const fetchingEmbeddingModels = ref(false)
const embeddingModelOptions = ref<Array<{ label: string; value: string }>>([])

// ── 扩展包安装状态 ─────────────────────────────────────
const extensionsStatus = ref<ExtensionsStatus | null>(null)
const extensionsChecking = ref(false)
const extensionsInstalling = ref(false)
const extensionsInstallLog = ref<string[]>([])
const extensionsInstallPercent = ref(0)
let extensionsAbortCtrl: AbortController | null = null

async function checkExtensionsStatus() {
  extensionsChecking.value = true
  try {
    extensionsStatus.value = await settingsApi.getExtensionsStatus()
  } catch {
    // 扩展包状态与网关连接无关。
  } finally {
    extensionsChecking.value = false
  }
}

function startInstallExtensions() {
  if (extensionsInstalling.value) return
  extensionsInstalling.value = true
  extensionsInstallLog.value = []
  extensionsInstallPercent.value = 0

  extensionsAbortCtrl = settingsApi.installExtensions({
    onEvent: (event: InstallEvent) => {
      if (event.type === 'progress' && event.percent !== undefined) {
        extensionsInstallPercent.value = event.percent
      }
      // 只记录重要日志（避免刷屏）
      if (['info', 'success', 'error', 'warn', 'done'].includes(event.type)) {
        extensionsInstallLog.value.push(event.message)
        // 只保留最近 50 条
        if (extensionsInstallLog.value.length > 50) {
          extensionsInstallLog.value = extensionsInstallLog.value.slice(-50)
        }
      }
    },
    onDone: (success) => {
      extensionsInstalling.value = false
      if (success) {
        extensionsInstallLog.value.push('✅ 安装完成！请重启服务以生效。')
        extensionsInstallPercent.value = 100
      } else {
        extensionsInstallLog.value.push('安装失败，请检查网络后重试')
      }
      void checkExtensionsStatus()
    },
    onError: (err) => {
      extensionsInstalling.value = false
      extensionsInstallLog.value.push(`错误: ${err.message}`)
    },
  })
}

function cancelInstallExtensions() {
  extensionsAbortCtrl?.abort()
  extensionsInstalling.value = false
  extensionsInstallLog.value.push('已取消安装')
}

const embeddingForm = ref<EmbeddingConfig>({
  mode: 'local',
  api_key: '',
  base_url: '',
  model: '',
  use_gpu: true,
  model_path: '',
})

const testing = ref(false)
const notice = ref<{ type: 'success' | 'error', text: string }>()
const canConnect = computed(() => {
  const { base_url, api_key } = embeddingForm.value
  return !!base_url.trim() && (!!api_key.trim() || isLocalGateway(base_url))
})
let revision = 0
watch(embeddingForm, () => { revision++; notice.value = undefined }, { deep: true, flush: 'sync' })

function changeEndpoint(base: string) {
  if (base === embeddingForm.value.base_url) return
  embeddingForm.value.base_url = base
  embeddingForm.value.api_key = ''
  embeddingModelOptions.value = []
}

async function testEmbedding() {
  const requested = revision
  testing.value = true
  try {
    const { dimension } = await settingsApi.testEmbedding({ ...embeddingForm.value })
    if (revision === requested) notice.value = { type: 'success', text: '单条和批量测试通过，向量维度为 ' + dimension }
  } catch (err) {
    if (revision === requested) notice.value = { type: 'error', text: err instanceof Error ? err.message : '嵌入连接失败，请检查网关和模型。' }
  } finally {
    testing.value = false
  }
}

async function loadEmbeddingConfig() {
  embeddingLoading.value = true
  try {
    const cfg = await settingsApi.getEmbeddingConfig()
    embeddingForm.value = cfg
    if (cfg.model) {
      embeddingModelOptions.value = [{ label: cfg.model, value: cfg.model }]
    }
  } catch {
    notice.value = { type: 'error', text: '读取嵌入配置失败，请重新打开设置。' }
    embeddingLoaded = false
  } finally {
    embeddingLoading.value = false
  }
}

async function handleSaveEmbedding() {
  embeddingSaving.value = true
  try {
    const result = await settingsApi.updateEmbeddingConfig({ ...embeddingForm.value })
    embeddingForm.value = result
    notice.value = { type: 'success', text: '嵌入配置已保存。' }
  } catch {
    notice.value = { type: 'error', text: '保存失败，请检查嵌入配置。' }
  } finally {
    embeddingSaving.value = false
  }
}

async function handleFetchEmbeddingModels() {
  const requested = revision
  fetchingEmbeddingModels.value = true
  try {
    const models = await settingsApi.fetchEmbeddingModels({
      provider: 'openai',
      api_key: embeddingForm.value.api_key,
      base_url: embeddingForm.value.base_url,
    })
    if (revision !== requested) return
    notice.value = undefined
    embeddingModelOptions.value = models.map((m: string) => ({ label: m, value: m }))
  } catch {
    if (revision === requested) notice.value = { type: 'error', text: '获取模型列表失败，也可直接输入模型 ID 并测试连接。' }
  } finally {
    fetchingEmbeddingModels.value = false
  }
}

function openPanel() {
  showPanel.value = true
}

// ── 延迟加载：切换到 embedding tab 时才加载配置和扩展状态 ──
let embeddingLoaded = false
watch(drawerTab, (tab) => {
  if (tab === 'embedding' && !embeddingLoaded) {
    embeddingLoaded = true
    void loadEmbeddingConfig()
    void checkExtensionsStatus()
  }
})
</script>

<style scoped>
.ai-console-modal-header,
.drawer-tab-switch {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
}
.modal-header-title {
  font-size: var(--font-size-title);
  font-weight: var(--font-weight-strong);
  color: var(--app-text-primary);
}
.drawer-tab-switch {
  gap: 2px;
  padding: 3px;
  border-radius: 9px;
  background: var(--app-surface-subtle);
  border: 1px solid var(--app-border);
}
.drawer-tab-switch button {
  border: 0;
  background: transparent;
  font: inherit;
  font-size: var(--font-size-label);
  color: var(--app-text-muted);
  padding: 5px 14px;
  border-radius: 6px;
  cursor: pointer;
}
.drawer-tab-switch button[aria-pressed="true"] {
  background: var(--app-surface);
  color: var(--color-brand);
  box-shadow: 0 1px 4px var(--app-border-strong);
}
.embedding-tip { margin-bottom: 16px }

/* ── 嵌入模型区域 ─────────────────────────────────── */
.embedding-config-section {
  margin-top: 8px;
}

.embedding-mode-switch {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 16px 0 8px;
}

.emb-mode-label {
  font-size: var(--font-size-label);
  color: var(--app-text-muted);
  transition: color 0.2s;
  font-weight: var(--font-weight-medium);
}

.emb-mode-label.active {
  color: var(--app-text-primary);
  font-weight: var(--font-weight-strong);
}

.emb-local-info { padding: 0 4px; }

.emb-local-card {
  background: var(--color-success-light);
  border: 1px solid rgba(34, 197, 94, 0.25);
  border-radius: var(--app-radius-md);
  padding: 14px 18px;
}

[data-theme='dark'] .emb-local-card,
[data-theme='anchor'] .emb-local-card {
  background: rgba(34, 197, 94, 0.08);
  border-color: rgba(34, 197, 94, 0.15);
}

.emb-local-name {
  font-weight: var(--font-weight-strong);
  font-size: var(--font-size-body);
  color: var(--color-success);
  margin-bottom: 3px;
}

.emb-local-desc {
  font-size: var(--font-size-label);
  color: var(--color-success);
  opacity: 0.75;
}

.emb-cloud-form { padding: 0 4px; }

/* ── 扩展包安装区域 ─────────────────────────────── */
.ext-install-section {
  margin-top: 12px;
}

.ext-install-section .mb-3 {
  margin-bottom: 12px;
}

.ext-install-actions {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 8px;
}

.ext-install-progress {
  margin-top: 12px;
  border: 1px solid var(--app-border, rgba(128, 128, 128, 0.2));
  border-radius: var(--app-radius-md, 8px);
  padding: 12px;
  background: var(--app-surface-subtle, rgba(0, 0, 0, 0.02));
}

.ext-install-log {
  max-height: 160px;
  overflow-y: auto;
  margin-top: 8px;
  font: var(--type-code);
  user-select: text;
}

.ext-log-line {
  color: var(--app-text-secondary);
  word-break: break-all;
}

.ext-log-dim {
  color: var(--app-text-muted);
}

.model-row {
  display: flex;
  gap: 8px;
  width: 100%;
}

</style>

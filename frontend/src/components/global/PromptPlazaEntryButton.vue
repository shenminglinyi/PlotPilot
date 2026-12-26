<template>
  <div>
    <button v-if="appearance === 'sidebar'" type="button" class="pp-nav" aria-label="提示词广场" title="提示词广场" @mouseenter="prefetchPromptPlaza" @focus="prefetchPromptPlaza" @click="openModal">
      <Prompt /><span>提示词广场</span>
    </button>
    <teleport to="body">
      <n-modal
        v-model:show="showModal"
        preset="card"
        title=""
        :style="{ width: '92vw', maxWidth: '1100px', height: '85vh', marginTop: '5vh' }"
        :bordered="true"
        :segmented="{ content: true, footer: 'soft' }"
        :mask-closable="true"
        :close-on-esc="true"
        @after-leave="onModalClose"
      >
        <!-- 弹窗头部 -->
        <template #header>
          <div class="modal-header">
            <div class="modal-header-left">
              <Prompt :size="21" />
              <span class="modal-header-title">提示词广场</span>
              <n-tag size="small" type="info" :bordered="false" v-if="stats">
                {{ stats.total_nodes }} 个 · {{ stats.total_versions }} 版本
              </n-tag>
            </div>
            <div class="modal-header-actions">
              <n-button size="small" secondary @click="handleExport">
                导出
              </n-button>
              <n-button size="small" secondary @click="triggerImport">
                导入
              </n-button>
            </div>
          </div>
        </template>

        <!-- 弹窗内容 -->
        <div class="modal-body">
          <PromptPlaza
            v-if="showModal"
            :seed-stats="stats"
            ref="plazaRef"
            @refresh-stats="onPlazaRefreshStats"
          />
        </div>

        <!-- 弹窗底部 -->
        <template #footer>
          <div class="modal-footer-hint">
            内置提示词支持版本管理，自定义修改会自动创建新版本快照
          </div>
        </template>
      </n-modal>
    </teleport>

    <!-- 导入弹窗 -->
    <n-modal
      v-model:show="showImportModal"
      preset="dialog"
      title="导入提示词"
      positive-text="导入"
      negative-text="取消"
      @positive-click="handleImport"
      style="max-width: 520px"
    >
      <div class="import-body">
        <p class="import-hint">选择一个 JSON 文件，将覆盖或新增提示词节点。</p>
        <n-upload
          accept=".json"
          :max="1"
          :show-file-list="true"
          @change="handleFileSelect"
        >
          <n-button>选择文件</n-button>
        </n-upload>
      </div>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import { Prompt } from '@/components/icons'
defineExpose({ open: openModal })
import { ref, onMounted, defineAsyncComponent, h } from 'vue'
import {
  NModal, NTag, NButton,
  NUpload, useMessage, NSpin,
} from 'naive-ui'
import { promptPlazaApi, type PromptStats } from '../../api/llmControl'
import { formatApiError } from '../../utils/apiError'

const PromptPlaza = defineAsyncComponent({
  loader: () => import('../workbench/PromptPlaza.vue'),
  delay: 0,
  loadingComponent: {
    name: 'PromptPlazaChunkLoading',
    setup() {
      return () =>
        h(
          'div',
          { class: 'plaza-chunk-loading' },
          h(NSpin, { size: 'large', description: '加载提示词广场…' }),
        )
    },
  },
})

type Appearance = 'sidebar' | 'topbar'

withDefaults(defineProps<{
  appearance?: Appearance
}>(), {
  appearance: 'sidebar',
})

const message = useMessage()
const showModal = ref(false)
const stats = ref<PromptStats | null>(null)
const plazaRef = ref<{ loadData: () => Promise<void> } | null>(null)

// 导入相关
const showImportModal = ref(false)
const importFileContent = ref('')

function openModal() {
  showModal.value = true
}

function onModalClose() {
  loadStats()
}

async function loadStats() {
  try {
    const res = await promptPlazaApi.getStats()
    const data = res as unknown as PromptStats
    stats.value = data
  } catch {
    // 静默
  }
}

// ---- 导出 ----
async function handleExport() {
  try {
    const res = await promptPlazaApi.exportAll()
    const blob = new Blob([JSON.stringify(res, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `prompts-backup-${new Date().toISOString().slice(0, 10)}.json`
    a.click()
    URL.revokeObjectURL(url)
    message.success('导出成功')
  } catch (e: unknown) {
    const err = e as { message?: string }
    message.error(err?.message || '导出失败')
  }
}

// ---- 导入 ----
function triggerImport() {
  importFileContent.value = ''
  showImportModal.value = true
}

function handleFileSelect(data: { file: { file?: File | null }; fileList: Array<{ file?: File | null }>; event?: Event | ProgressEvent<EventTarget> }) {
  const f = data.file?.file
  if (!f) return
  const reader = new FileReader()
  reader.onload = (e) => {
    importFileContent.value = e.target?.result as string || ''
  }
  reader.readAsText(f)
}

async function handleImport() {
  if (!importFileContent.value) {
    message.warning('请先选择文件')
    return false
  }
  try {
    const data = JSON.parse(importFileContent.value) as Parameters<typeof promptPlazaApi.importData>[0]
    if (!data.prompts || !Array.isArray(data.prompts)) {
      message.error('JSON 中需包含 prompts 数组')
      return false
    }
    const result = await promptPlazaApi.importData(data)
    message.success(result.message || '导入成功')
    if (result.errors?.length) {
      message.warning(`部分条目未导入：${result.errors.slice(0, 3).join('；')}`)
    }
    showImportModal.value = false
    await plazaRef.value?.loadData?.()
    return true
  } catch (e: unknown) {
    message.error(formatApiError(e, '导入失败，请检查 JSON 格式'))
    return false
  }
}

function onPlazaRefreshStats(payload: PromptStats | null) {
  if (payload != null) {
    stats.value = payload
    return
  }
  void loadStats()
}

let plazaChunkPrefetchStarted = false
function prefetchPromptPlaza() {
  if (plazaChunkPrefetchStarted) return
  plazaChunkPrefetchStarted = true
  void import('../workbench/PromptPlaza.vue')
}

onMounted(() => {
  loadStats()
})
</script>

<style scoped>
.modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
}
.modal-header-left {
  display: flex;
  align-items: center;
  gap: 8px;
}
.modal-header-icon {
  width: 28px;
  height: 28px;
  border-radius: 9px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, var(--color-plaza, #059669), var(--color-plaza-hover, #047857));
  color: var(--app-text-inverse);
  font-size: var(--font-size-label);
  font-weight: var(--font-weight-display);
  letter-spacing: var(--tracking-title);
}
.modal-header-title {
  font-size: var(--font-size-section);
  font-weight: var(--font-weight-strong);
  color: var(--app-text-primary);
}
.modal-header-actions {
  display: flex;
  gap: 6px;
}

/* ── Modal Body ──────────────────────────── */
.modal-body {
  height: calc(85vh - 120px);
  overflow: hidden;
  border-radius: var(--app-radius-md, 8px);
}

.plaza-chunk-loading {
  display: flex;
  align-items: center;
  justify-content: center;
  min-height: min(360px, 50vh);
}

/* ── Modal Footer ────────────────────────── */
.modal-footer-hint {
  font-size: var(--font-size-caption);
  color: var(--app-text-muted);
}

/* ── 导入区域 ────────────────────────────── */
.import-body {
  margin-top: 8px;
}
.import-hint {
  font-size: var(--font-size-label);
  color: var(--app-text-muted);
  margin-bottom: 12px;
}
</style>

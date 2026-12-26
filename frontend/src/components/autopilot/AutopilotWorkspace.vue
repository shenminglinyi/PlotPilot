<template>
  <div class="ap-workspace">
    <AutopilotShellNav>
      <n-button v-if="progress?.isRunning" size="small" type="error" secondary
        :loading="progress.toggling" @click="progress.stop()">
        <Stop :size="15" /> 停止托管
      </n-button>
    </AutopilotShellNav>

    <div class="ap-workspace__body">
      <!-- 驾驶舱保留挂载以维持写作 SSE；其它重页面按需挂载，避免隐藏图表/DAG 常驻吃内存。 -->
      <section
        v-show="workspace.activeTab === 'cockpit'"
        class="ap-workspace__pane ap-workspace__pane--cockpit"
        role="tabpanel" tabindex="0" id="ap-pane-cockpit" aria-labelledby="ap-tab-cockpit"
      >
        <AutopilotPanel
          ref="progress"
          :chapter-count="chapterCount"
          class="ap-workspace__cockpit-panel"
          :novel-id="novelId"
          :render-live-preview="(cockpitVisible ?? true) && workspace.activeTab === 'cockpit'"
          @status-change="onStatusChange"
          @chapter-content-update="onChapterContentUpdate"
          @chapter-chunk="onChapterChunk"
          @desk-refresh="onDeskRefresh"
          @beats-planned="onBeatsPlanned"
        />
      </section>

      <section
        v-show="workspace.activeTab === 'governance'"
        class="ap-workspace__pane ap-workspace__pane--governance"
        role="tabpanel" tabindex="0" id="ap-pane-governance" aria-labelledby="ap-tab-governance"
      >
        <NarrativeGovernanceCockpit v-if="workspace.activeTab === 'governance'" :novel-id="novelId" />
      </section>

      <section
        v-show="workspace.activeTab === 'dashboard'"
        class="ap-workspace__pane"
        role="tabpanel" tabindex="0" id="ap-pane-dashboard" aria-labelledby="ap-tab-dashboard"
      >
        <template v-if="workspace.activeTab === 'dashboard' && cockpitVisible !== false">
          <AutopilotMetricsDashboard v-if="hasManuscript" ref="metricsRef" :novel-id="novelId" />
          <div v-else class="ap-empty">
            <Activity :size="32" />
            <strong>等待第一章正文</strong>
            <span>完成章节并生成分析后，这里会显示张力曲线和文风变化。</span>
            <button type="button" class="pp-button" @click="workspace.setTab('cockpit')">查看托管进度</button>
          </div>
        </template>
      </section>

      <n-drawer v-model:show="workspace.operationsOpen" width="min(1120px, 96vw)" placement="right">
        <n-drawer-content title="运行详情" closable :body-content-style="{ height: '100%', padding: 0, overflow: 'hidden' }">
          <AutopilotOperationsView
            v-if="workspace.operationsOpen"
            :novel-id="novelId"
            @desk-refresh="onOpsDeskRefresh"
            @chapter-metrics-refresh="onChapterMetricsRefresh"
          />
        </n-drawer-content>
      </n-drawer>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Activity, Stop } from '@/components/icons'
import { onBeforeUnmount, computed, defineAsyncComponent, ref, toRef, watch, nextTick } from 'vue'
import { useAutopilotWorkspaceStore } from '@/stores/autopilotWorkspaceStore'
import { useDAGSSE } from '@/composables/useDAGSSE'
import AutopilotShellNav from './AutopilotShellNav.vue'
import AutopilotPanel from './AutopilotPanel.vue'

const NarrativeGovernanceCockpit = defineAsyncComponent(() => import('./NarrativeGovernanceCockpit.vue'))
const AutopilotMetricsDashboard = defineAsyncComponent(() => import('./AutopilotMetricsDashboard.vue'))
const AutopilotOperationsView = defineAsyncComponent(() => import('./AutopilotOperationsView.vue'))

const props = defineProps<{
  novelId: string
  chapterCount: number
  hasManuscript: boolean
  cockpitVisible?: boolean
}>()

const emit = defineEmits<{
  'status-change': [status: Record<string, unknown>]
  'chapter-content-update': [data: { chapterNumber: number; content: string; wordCount: number }]
  'chapter-chunk': [data: { chunk: string; beatIndex: number; content: string; chapterNumber: number }]
  'desk-refresh': []
  'beats-planned': [payload: { chapterNumber: number; beats: Array<Record<string, unknown>> }]
  'chapter-metrics-refresh': []
}>()

const workspace = useAutopilotWorkspaceStore()
const metricsRef = ref<{ relayoutTension?: () => void; bumpRefresh?: () => void } | null>(null)
const progress = ref<InstanceType<typeof AutopilotPanel> | null>(null)
const operationsActive = computed(() =>
  workspace.operationsOpen && props.cockpitVisible !== false && workspace.operationsSubview !== 'protection'
)

watch(() => props.novelId, () => {
  workspace.setTab('cockpit')
  workspace.operationsOpen = false
}, { immediate: true })
onBeforeUnmount(() => { workspace.operationsOpen = false })

/** DAG/日志 SSE 只在监控页打开时连接；写作正文 SSE 仍由驾驶舱常驻维护。 */
useDAGSSE(toRef(props, 'novelId'), operationsActive)

watch(
  () => workspace.activeTab,
  (tab) => {
    if (tab === 'dashboard') {
      void nextTick(() => {
        requestAnimationFrame(() => metricsRef.value?.relayoutTension?.())
      })
    }
  },
)

function onOpsDeskRefresh() {
  emit('desk-refresh')
}

function onChapterMetricsRefresh() {
  metricsRef.value?.bumpRefresh?.()
  emit('chapter-metrics-refresh')
}

function onStatusChange(status: Record<string, unknown>) {
  emit('status-change', status)
}

function onChapterContentUpdate(data: { chapterNumber: number; content: string; wordCount: number }) {
  emit('chapter-content-update', data)
}

function onChapterChunk(data: { chunk: string; beatIndex: number; content: string; chapterNumber: number }) {
  emit('chapter-chunk', data)
}

function onDeskRefresh() {
  emit('desk-refresh')
}

function onBeatsPlanned(payload: { chapterNumber: number; beats: Array<Record<string, unknown>> }) {
  emit('beats-planned', payload)
}
</script>

<style scoped>
.ap-workspace {
  container-type: inline-size;
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: var(--app-page-bg);
}

.ap-workspace__body {
  flex: 1;
  min-height: 0;
  position: relative;
  overflow: hidden;
}

.ap-workspace__pane {
  position: absolute;
  inset: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: var(--app-surface);
}

.ap-workspace__pane--cockpit {
  overflow-y: auto;
  background: var(--app-page-bg);
}

.ap-workspace__pane--governance {
  overflow: hidden;
  background: var(--app-page-bg);
}

.ap-workspace__cockpit-panel {
  flex-shrink: 0;
  margin: 12px 16px 16px;
}

.ap-empty {
  margin: auto;
  padding: 28px;
  display: grid;
  justify-items: center;
  gap: 14px;
  text-align: center;
  color: var(--app-text-secondary);
}
.ap-empty strong { font-size: var(--font-size-title); color: var(--app-text-primary); }
.ap-empty :deep(svg) { color: var(--color-brand); }
</style>

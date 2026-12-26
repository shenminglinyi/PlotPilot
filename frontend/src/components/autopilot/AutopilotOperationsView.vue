<template>
  <div class="ap-ops" :class="{ 'ap-ops--dag': subview === 'dag' }">
    <header class="ap-ops__bar">
      <div class="pp-options" role="group" aria-label="运行详情视图">
        <button v-for="item in views" :key="item.id" type="button" class="pp-choice"
          :aria-pressed="item.id === subview" @click="subview = item.id">
          {{ item.label }}
        </button>
      </div>
    </header>

    <AutopilotDAGView
      v-if="subview === 'dag'"
      :novel-id="novelId"
      @desk-refresh="handleMonitorRefresh"
    />

    <div v-else-if="subview === 'protection'" class="ap-ops__protection">
      <CircuitBreakerStatus
        :novel-id="novelId"
        :refresh-key="0"
        @breaker-open="message.error('连续错误过多，托管已停止')"
        @breaker-reset="handleBreakerReset"
      />
    </div>

    <div v-else class="ap-ops__monitor">
      <AutopilotTerminalLog
        class="ap-ops__log"
        :novel-id="novelId"
        @desk-refresh="handleMonitorRefresh"
        @chapter-metrics-refresh="handleChapterMetricsRefresh"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import { storeToRefs } from 'pinia'
import { useAutopilotWorkspaceStore } from '@/stores/autopilotWorkspaceStore'
import AutopilotTerminalLog from './AutopilotTerminalLog.vue'
import { defineAsyncComponent } from 'vue'
import { useMessage } from 'naive-ui'

const AutopilotDAGView = defineAsyncComponent(() => import('./AutopilotDAGView.vue'))
const CircuitBreakerStatus = defineAsyncComponent(() => import('./CircuitBreakerStatus.vue'))
const message = useMessage()
const views = [
  { id: 'monitor', label: '运行日志' },
  { id: 'dag', label: '流程图' },
  { id: 'protection', label: '熔断保护' },
] as const

const props = defineProps<{
  novelId: string
}>()

const emit = defineEmits<{
  'desk-refresh': []
  'chapter-metrics-refresh': []
}>()

const workspace = useAutopilotWorkspaceStore()
const { operationsSubview: subview } = storeToRefs(workspace)

function handleBreakerReset() {
  message.success('熔断器已重置，可以重新启动托管')
  emit('desk-refresh')
}

function handleMonitorRefresh() {
  emit('desk-refresh')
}

function handleChapterMetricsRefresh() {
  emit('chapter-metrics-refresh')
}
</script>

<style scoped>
.ap-ops {
  height: 100%;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: var(--app-surface);
}

.ap-ops--dag {
  min-height: 0;
}

.ap-ops__bar {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 16px;
  border-bottom: 1px solid var(--app-border);
  background: var(--app-surface);
}

.ap-ops__protection {
  padding: 20px;
  overflow-y: auto;
}

.ap-ops__monitor {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.ap-ops__log {
  flex: 1;
  min-height: 0;
  padding: 10px 14px 14px;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.ap-ops__log :deep(.terminal-log-root),
.ap-ops__log :deep(.terminal-log) {
  flex: 1;
  min-height: 0;
}
</style>

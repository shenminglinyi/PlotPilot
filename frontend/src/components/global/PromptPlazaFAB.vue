<template>
  <teleport to="body">
    <div class="plaza-fab-shell">
      <!-- FAB 主按钮 -->
      <button
        ref="fabRef"
        type="button"
        class="plaza-fab-main"
        :class="{ 'is-open': showDrawer }"
        aria-label="打开提示词广场"
        @click="toggleDrawer"
      >
        <span class="fab-glow"></span>
        <span class="fab-content">
          <span class="fab-icon"><PpPrompt /></span>
          <span v-if="showDrawer" class="fab-label">提示词广场</span>
        </span>
        <!-- 角标：提示词数量 -->
        <span v-if="promptCount > 0" class="fab-badge">{{ promptCount }}</span>
      </button>

      <!-- 抽屉 -->
      <n-drawer
        :show="showDrawer"
        placement="right"
        :width="720"
        :close-on-esc="true"
        :mask-closable="true"
        @update:show="handleDrawerChange"
      >
        <n-drawer-content
          closable
          :header-style="{ padding: '16px 20px' }"
          :native-scrollbar="false"
          :body-content-style="{ padding: 0, overflow: 'hidden' }"
        >
          <template #header>
            <div class="drawer-header">
              <div class="drawer-title-row">
                <span class="drawer-icon"><PpPrompt /></span>
                <span class="drawer-title">提示词广场</span>
                <n-tag size="small" type="info" :bordered="false" v-if="stats">
                  {{ stats.total_nodes }} 个 · {{ stats.total_versions }} 版本
                </n-tag>
              </div>
              <p class="drawer-subtitle">
                浏览、编辑、版本管理所有 AI 提示词
              </p>
            </div>
          </template>

          <PromptPlaza
            v-if="showDrawer"
            ref="plazaRef"
            :seed-stats="stats"
            @refresh-stats="onPlazaRefreshStats"
          />
        </n-drawer-content>
      </n-drawer>
    </div>
  </teleport>
</template>

<script setup lang="ts">
import { Prompt as PpPrompt } from '@/components/icons'
import { ref, onMounted, onUnmounted, watch, defineAsyncComponent, h, nextTick } from 'vue'
import { NDrawer, NDrawerContent, NTag, NSpin } from 'naive-ui'
import { promptPlazaApi, type PromptStats } from '../../api/llmControl'
import { usePromptPlazaBridge } from '../../stores/promptPlazaBridge'
import { runtimePerformance } from '../../config/performance'

const PromptPlaza = defineAsyncComponent({
  loader: () => import('../workbench/PromptPlaza.vue'),
  delay: 0,
  loadingComponent: {
    setup() {
      return () =>
        h(
          'div',
          { style: 'display:flex;align-items:center;justify-content:center;min-height:240px' },
          h(NSpin, { size: 'large', description: '加载提示词广场…' }),
        )
    },
  },
})

const fabRef = ref<HTMLButtonElement>()
const showDrawer = ref(false)
const promptCount = ref(0)
const stats = ref<PromptStats | null>(null)
const plazaBridge = usePromptPlazaBridge()
let selectNodeTimer: ReturnType<typeof setTimeout> | null = null

function scheduleSelectNode(nodeKey: string) {
  if (selectNodeTimer) {
    clearTimeout(selectNodeTimer)
    selectNodeTimer = null
  }
  void nextTick()
  selectNodeTimer = setTimeout(() => {
    selectNodeTimer = null
    plazaRef.value?.selectNodeByKey?.(nodeKey)
  }, runtimePerformance.workbench.promptPlazaSelectDelayMs)
}

// ★ 监听 DAG → 提示词广场联动请求
watch(() => plazaBridge.shouldOpenPlaza, (shouldOpen) => {
  if (shouldOpen) {
    const nodeKey = plazaBridge.consumeOpenRequest()
    showDrawer.value = true
    if (nodeKey) {
      scheduleSelectNode(nodeKey)
    }
  }
})

const plazaRef = ref<{ loadData: () => Promise<void>; selectNodeByKey: (k: string) => void } | null>(null)

function toggleDrawer() {
  showDrawer.value = !showDrawer.value
}

function handleDrawerChange(val: boolean) {
  showDrawer.value = val
}

async function loadStats() {
  try {
    const res = await promptPlazaApi.getStats()
    const data = res as unknown as PromptStats
    stats.value = data
    promptCount.value = data?.total_nodes || 0
  } catch {
    // 静默失败
  }
}

function onPlazaRefreshStats(payload: PromptStats | null) {
  if (payload != null) {
    stats.value = payload
    promptCount.value = payload.total_nodes || 0
    return
  }
  void loadStats()
}

onMounted(() => {
  loadStats()
})

// 暴露方法供外部调用
defineExpose({
  open: () => { showDrawer.value = true },
  close: () => { showDrawer.value = false },
  selectNode: (nodeKey: string) => {
    showDrawer.value = true
    scheduleSelectNode(nodeKey)
  },
})

onUnmounted(() => {
  if (selectNodeTimer) {
    clearTimeout(selectNodeTimer)
    selectNodeTimer = null
  }
})
</script>

<style scoped>
.plaza-fab-shell {
  position: fixed;
  z-index: 890; /* 略低于 AI 控制台的 900 */
}

/* ---- FAB 主按钮 ---- */
.plaza-fab-main {
  position: fixed;
  bottom: 24px;
  right: 80px; /* 在 AI 控制台左边 */
  width: 52px;
  height: 52px;
  border-radius: 16px;
  border: none;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, var(--color-brand), var(--color-purple));
  color: var(--app-text-inverse);
  box-shadow:
    0 4px 14px var(--color-brand-border),
    0 2px 6px rgba(0, 0, 0, 0.1);
  transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
  outline: none;
  overflow: visible;
}
.plaza-fab-main:hover {
  transform: translateY(-2px) scale(1.05);
  box-shadow:
    0 8px 24px var(--color-brand-glow, rgba(99, 102, 241, 0.45)),
    0 4px 10px rgba(0, 0, 0, 0.15);
}
.plaza-fab-main:active {
  transform: scale(0.96);
}
.plaza-fab-main.is-open {
  background: linear-gradient(135deg, var(--color-brand-pressed), var(--color-purple));
  box-shadow:
    0 2px 8px rgba(79, 70, 229, 0.3),
    inset 0 1px 0 rgba(255, 255, 255, 0.15);
}

.fab-glow {
  position: absolute;
  inset: -2px;
  border-radius: 18px;
  background: conic-gradient(
    from 180deg,
    transparent,
    rgba(167, 139, 250, 0.4),
    transparent,
    rgba(99, 102, 241, 0.4),
    transparent
  );
  opacity: 0;
  transition: opacity 0.3s;
  z-index: -1;
  animation: glow-spin 4s linear infinite paused;
}
.plaza-fab-main:hover .fab-glow,
.plaza-fab-main.is-open .fab-glow {
  opacity: 1;
  animation-play-state: running;
}
@keyframes glow-spin {
  to { transform: rotate(360deg); }
}

.fab-content {
  display: flex;
  align-items: center;
  gap: 6px;
  position: relative;
  z-index: 1;
}
.fab-icon {
  font-size: var(--font-size-page);
  line-height: var(--line-height-single);
  transition: transform 0.3s;
}
.plaza-fab-main:hover .fab-icon,
.plaza-fab-main.is-open .fab-icon {
  transform: scale(1.15) rotate(-5deg);
}
.fab-label {
  font-size: var(--font-size-label);
  font-weight: var(--font-weight-strong);
  white-space: nowrap;
  letter-spacing: var(--tracking-label);
  animation: fade-in 0.25s ease-out;
}
@keyframes fade-in {
  from { opacity: 0; transform: translateX(8px); }
  to { opacity: 1; transform: translateX(0); }
}

/* 角标 */
.fab-badge {
  position: absolute;
  top: -4px;
  right: -4px;
  min-width: 20px;
  height: 20px;
  padding: 0 5px;
  border-radius: 10px;
  background: var(--color-danger);
  color: var(--app-text-inverse);
  font-size: var(--font-size-caption);
  font-weight: var(--font-weight-strong);
  line-height: var(--line-height-ui);
  text-align: center;
  border: 2px solid var(--app-surface);
  box-shadow: 0 2px 4px var(--color-danger-dim);
  pointer-events: none;
}

/* ---- 抽屉头部 ---- */
.drawer-header {
  width: 100%;
}
.drawer-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
}
.drawer-icon {
  font-size: var(--font-size-page);
}
.drawer-title {
  font-size: var(--font-size-title);
  font-weight: var(--font-weight-strong);
  color: var(--n-text-color-1, #333);
}
.drawer-subtitle {
  margin: 4px 0 0;
  font-size: var(--font-size-label);
  color: var(--n-text-color-3, #999);
  letter-spacing: normal;
}
</style>

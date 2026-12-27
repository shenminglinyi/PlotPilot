<template>
  <div class="workbench" :class="{ focused }">
    <StatsTopBar :slug="slug" :chapter-number="currentChapter?.number" :book-title="bookTitle" :focus="focused" @focus="focused = !focused" @open-settings="appSettingsShell.open()" />

    <n-spin :show="pageLoading" class="workbench-spin" description="加载工作台…">
      <div class="workbench-inner">
        <n-split class="desk-split"
          direction="horizontal"
          :min="WORKBENCH_SPLIT.sidebarMin"
          :max="WORKBENCH_SPLIT.sidebarMax"
          :default-size="WORKBENCH_SPLIT.sidebarDefault"
        >
          <template #1>
            <ChapterList
              ref="chapterListRef"
              :slug="slug"
              :chapters="chapters"
              :current-chapter-id="currentChapterId"
              :generation-prefs="generationPrefs"
              :writing-chapter-number="writingChapterNumber"
              :writing-pipeline-step="writingPipelineStep"
              @select="onSidebarChapterSelect"
              @back="goHome"
              @refresh="handleChapterUpdated"
              @plan-act="handlePlanAct"
            />
          </template>

          <template #2>
            <div class="wb-main-split" :class="{ 'wb-right-collapsed': rightCollapsed }">
              <n-split class="editor-split"
                direction="horizontal"
                :min="WORKBENCH_SPLIT.mainMin"
                :max="WORKBENCH_SPLIT.mainMax"
                :default-size="WORKBENCH_SPLIT.mainDefault"
              >
                <template #1>
                  <WorkArea
                    ref="workAreaRef"
                    :key="slug"
                    :focused="focused"
                    :slug="slug"
                    :book-title="bookTitle"
                    :chapters="chapters"
                    :current-chapter-id="currentChapterId"
                    :chapter-content="chapterContent"
                    :chapter-loading="chapterLoading"
                    :generation-prefs="generationPrefs"
                    @chapter-updated="handleChapterUpdated"
                    @select-chapter="handleChapterSelect"
                  />
                </template>

                <template #2>
                  <button v-if="rightCollapsed" class="wb-right-strip" aria-label="展开写作辅助面板" title="展开写作辅助面板" @click="toggleRight">
                    <PanelRight :size="18" />
                  </button>
                  <SettingsPanel
                    ref="settingsRef"
                    @open-checks="workAreaRef?.openGovernance()"
                    :key="slug"
                    v-show="!rightCollapsed"
                    :slug="slug"
                    :current-panel="rightPanel"
                    :current-chapter="currentChapter"
                    :generation-prefs="generationPrefs"
                    @update:current-panel="onSettingsPanelChange"
                    @collapse="toggleRight"
                  />
                </template>
              </n-split>
            </div>
          </template>
        </n-split>
      </div>
    </n-spin>

    <!-- 幕→章 AI 规划弹层 -->
    <ActPlanningModal
      v-model:show="showActPlanning"
      :act-id="actPlanningId"
      :act-title="actPlanningTitle"
      @confirmed="handleChapterUpdated"
    />
  </div>
</template>

<script setup lang="ts">
import { provideWorkbenchResources } from '@/composables/useWorkbenchResources'
import { PanelRight } from '@/components/icons'
import { lastManuscript, rememberManuscript } from '@/domain/readingPosition'
import { useMediaQuery } from '@vueuse/core'
import { chapterPreview } from '@/components/workbench/promptPlaza/chapterPreview'
import { provide, onMounted, onUnmounted, computed, ref, watch, defineAsyncComponent, type ComponentPublicInstance } from 'vue'
import { useRoute } from 'vue-router'
import { useMessage } from 'naive-ui'
import { useDebouncedTask } from '../composables/useDebouncedTask'
import { useWorkbench } from '../composables/useWorkbench'
import { useStatsStore } from '../stores/statsStore'
import { useWorkbenchRefreshStore } from '../stores/workbenchRefreshStore'
import { useAppSettingsShellStore } from '../stores/appSettingsShellStore'
import StatsTopBar from '../components/stats/StatsTopBar.vue'
import ChapterList from '../components/workbench/ChapterList.vue'
import WorkArea from '../components/workbench/WorkArea.vue'
import SettingsPanel from '../components/workbench/SettingsPanel.vue'
import {
  WORKBENCH_CHAPTER_DESK_CHANGE_EVENT,
  WORKBENCH_OPEN_SETTINGS_PANEL_EVENT,
  WORKBENCH_GENERATION_PREFS_UPDATED_EVENT,
  isWorkbenchSettingsPanelName,
} from '../workbench/deskEvents'
import { WORKBENCH_SPLIT } from '../design/layoutDensity'
import { storageKeys } from '@/config/storageKeys'
import { runtimePerformance } from '@/config/performance'
import { readStorageBoolean, writeStorageBoolean } from '@/utils/storage'

const ActPlanningModal = defineAsyncComponent(() => import('../components/workbench/ActPlanningModal.vue'))

const route = useRoute()
const message = useMessage()
const statsStore = useStatsStore()
const workbenchRefresh = useWorkbenchRefreshStore()
const appSettingsShell = useAppSettingsShellStore()

const slug = computed(() => String(route.params.slug ?? ''))

provideWorkbenchResources(slug)

const chapterListRef = ref<ComponentPublicInstance<{ refreshStoryTree: () => void }> | null>(null)
const settingsRef = ref<InstanceType<typeof SettingsPanel> | null>(null)
const workAreaRef = ref<ComponentPublicInstance<{
  ensureAssistedMode: () => void
  openGovernance: () => void
  streamingChapterNumber: import('vue').Ref<number | null>
  writingPipelineStep: import('vue').ComputedRef<number | null>
}> | null>(null)

const writingChapterNumber = computed(() => workAreaRef.value?.streamingChapterNumber?.value ?? null)
const writingPipelineStep = computed(() => workAreaRef.value?.writingPipelineStep?.value ?? null)

async function onSidebarChapterSelect(chapterId: number, title = '') {
  await handleChapterSelect(chapterId, title)
  workAreaRef.value?.ensureAssistedMode?.()
}

async function runChapterDeskReload() {
  await loadDesk()
  void statsStore.loadBookStats(slug.value, true).catch(() => {})
  window.dispatchEvent(new CustomEvent('plotpilot:bible-panel:soft-reload'))
  chapterListRef.value?.refreshStoryTree?.()
  workbenchRefresh.bumpAfterChapterDeskChange()
}

/** 合并短时间内的多次「整桌刷新」：全托管状态抖动 / 多源 emit 时只拉一次 API，减轻闪烁与日志刷屏 */
const chapterDeskReload = useDebouncedTask(
  runChapterDeskReload,
  () => runtimePerformance.workbench.deskReloadDebounceMs,
  {
    onError: () => {
      message.error('刷新工作台失败，请检查网络与后端是否已启动')
    },
  },
)

const handleChapterUpdated = () => {
  chapterDeskReload.schedule()
}

function onDeskChangeSignalFromPanels() {
  handleChapterUpdated()
}

function onOpenSettingsPanelFromChild(e: Event) {
  const panel = (e as CustomEvent<{ panel?: string }>).detail?.panel
  if (typeof panel === 'string' && isWorkbenchSettingsPanelName(panel)) {
    focused.value = false
    rightCollapsed.value = false
    settingsRef.value?.openPanel(panel)
  }
}

// 幕→章 规划弹层
const showActPlanning = ref(false)
const actPlanningId = ref('')
const actPlanningTitle = ref('')

const handlePlanAct = (actId: string, actTitle: string) => {
  actPlanningId.value = actId
  actPlanningTitle.value = actTitle
  showActPlanning.value = true
}

const focused = ref(false)
const narrow = useMediaQuery('(max-width: 1120px)')
const rightCollapsed = ref(readStorageBoolean(storageKeys.workbenchRightPanelCollapsed, narrow.value))
watch(narrow, small => {
  rightCollapsed.value = small || readStorageBoolean(storageKeys.workbenchRightPanelCollapsed)
})

function toggleRight() {
  rightCollapsed.value = !rightCollapsed.value
  writeStorageBoolean(storageKeys.workbenchRightPanelCollapsed, rightCollapsed.value)
}

const {
  bookTitle,
  chapters,
  generationPrefs,
  rightPanel,
  pageLoading,
  bookMeta,
  currentJobId,
  currentChapterId,
  chapterContent,
  chapterLoading,
  setRightPanel,
  loadDesk,
  reloadDeskForSlugChange,
  goHome,
  goToChapter,
  handleChapterSelect,
} = useWorkbench({ slug })

const currentChapter = computed(() => {
  if (!currentChapterId.value) return null
  return chapters.value.find(ch => ch.id === currentChapterId.value) || null
})

provide(chapterPreview, computed(() => {
  const chapter = currentChapter.value
  if (!chapter || chapterLoading.value) return null
  return { title: chapter.title, number: chapter.number, book: bookTitle.value, content: chapterContent.value }
}))

function onSettingsPanelChange(panel: string) {
  rightPanel.value = panel
}

function parseChapterQuery(q: unknown): number | null {
  if (q == null || q === '') return null
  const raw = Array.isArray(q) ? q[0] : q
  const n = Number(raw)
  return !Number.isNaN(n) && n >= 1 ? n : null
}

async function syncChapterFromRoute() {
  const recent = lastManuscript()
  const resume = recent?.slug === slug.value ? recent.chapter : null
  const n = parseChapterQuery(route.query.chapter) ?? (currentChapterId.value == null ? resume : null)
  if (n != null && chapters.value.some(ch => ch.number === n)) {
    await goToChapter(n)
    workAreaRef.value?.ensureAssistedMode?.()
  }
  rememberManuscript(slug.value, currentChapterId.value)
}

watch(currentChapterId, chapter => {
  if (chapter != null) rememberManuscript(slug.value, chapter)
})

function onGenerationPrefsUpdated() {
  void loadDesk()
  chapterListRef.value?.refreshStoryTree?.()
}

onMounted(async () => {
  window.addEventListener(WORKBENCH_CHAPTER_DESK_CHANGE_EVENT, onDeskChangeSignalFromPanels)
  window.addEventListener(WORKBENCH_OPEN_SETTINGS_PANEL_EVENT, onOpenSettingsPanelFromChild)
  window.addEventListener(WORKBENCH_GENERATION_PREFS_UPDATED_EVENT, onGenerationPrefsUpdated)
  try {
    await loadDesk()
    await syncChapterFromRoute()
  } catch {
    message.error('加载失败，请检查网络与后端是否已启动')
    bookTitle.value = slug.value
  } finally {
    pageLoading.value = false
  }
})

onUnmounted(() => {
  window.removeEventListener(WORKBENCH_CHAPTER_DESK_CHANGE_EVENT, onDeskChangeSignalFromPanels)
  window.removeEventListener(WORKBENCH_OPEN_SETTINGS_PANEL_EVENT, onOpenSettingsPanelFromChild)
  window.removeEventListener(WORKBENCH_GENERATION_PREFS_UPDATED_EVENT, onGenerationPrefsUpdated)
  chapterDeskReload.cancel()
})

watch(
  () => route.query.chapter,
  () => {
    void syncChapterFromRoute()
  }
)

watch(
  slug,
  async (next, prev) => {
    if (!next || prev === next) return
    try {
      await reloadDeskForSlugChange()
      await syncChapterFromRoute()
      void statsStore.loadBookStats(next, true).catch(() => {})
      chapterListRef.value?.refreshStoryTree?.()
      workbenchRefresh.bumpAfterChapterDeskChange()
    } catch {
      message.error('切换作品失败，请检查网络与后端是否已启动')
      bookTitle.value = next
    }
  }
)
</script>

<style scoped>
.workbench {
  height: 100vh;
  min-height: 0;
  max-height: 100vh;
  overflow: hidden;
  background: var(--app-page-bg, #f0f2f8);
  display: flex;
  flex-direction: column;
}

.workbench-spin {
  flex: 1;
  min-height: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.workbench-spin :deep(.n-spin-content) {
  flex: 1;
  min-height: 0;
  height: auto;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.workbench-inner {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.workbench-inner :deep(.n-split) {
  flex: 1;
  min-height: 0;
  height: 100%;
}

.workbench-inner :deep(.n-split-pane-1),
.workbench-inner :deep(.n-split-pane-2) {
  min-height: 0;
  overflow: hidden;
}

/* ── Right sidebar collapse ─────────────────────────── */

.wb-main-split {
  height: 100%;
  width: 100%;
  overflow: hidden;
}

/* Only resize the shell splits. Nested editor panes keep their own width. */
.wb-right-collapsed :deep(.editor-split > .n-split-pane-1),
.focused :deep(.desk-split > .n-split-pane-2),
.focused :deep(.editor-split > .n-split-pane-1) {
  flex: 1 1 0 !important;
  min-width: 0;
}
.wb-right-collapsed :deep(.editor-split > .n-split-pane-2) {
  flex: 0 0 36px !important;
  min-width: 0;
}
.wb-right-collapsed :deep(.editor-split > .n-split__resize-trigger-wrapper),
.focused :deep(.desk-split > .n-split-pane-1),
.focused :deep(.editor-split > .n-split-pane-2),
.focused :deep(:is(.desk-split, .editor-split) > .n-split__resize-trigger-wrapper) {
  display: none;
}
.wb-right-strip {
  height: 100%; width: 100%; padding-top: 18px; cursor: pointer;
  display: flex; align-items: flex-start; justify-content: center; border: none;
  background: var(--app-surface); color: var(--app-text-muted);
}
.wb-right-strip:hover { background: var(--pp-selected); color: var(--color-brand) }
.focused .wb-main-split { max-width: 1040px; margin-inline: auto }
</style>

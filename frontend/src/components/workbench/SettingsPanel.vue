<template>
  <div class="right-panel">
    <!-- Tab 分组切换器 -->
    <div class="tab-group-bar">
      <button
        v-for="g in TAB_GROUPS"
        :key="g.value"
        class="tab-group-btn"
        :aria-pressed="activeGroup === g.value"
        :class="{ 'tab-group-btn--active': activeGroup === g.value }"
        @click="switchGroup(g.value)"
      >
        {{ g.label }}
      </button>
      <button class="tab-group-btn wide-view" type="button" @click="showEvolution = true">
        <Branch :size="15" />全书脉络<ArrowUpRight :size="13" />
      </button>
      <button class="tab-collapse-btn" aria-label="收起写作辅助面板" title="收起面板" @click="emit('collapse')"><PpPanelRight /></button>
    </div>

    <n-tabs
      v-for="group in TAB_GROUPS"
      v-show="activeGroup === group.value"
      :key="group.value"
      :value="selection[group.value]"
      type="line"
      size="small"
      class="settings-tabs"
      justify-content="space-evenly"
      :tabs-padding="4"
      @update:value="openPanel"
    >
      <n-tab-pane
        v-for="tab in group.tabs"
        :key="tab.name"
        :name="tab.name"
        :display-directive="tab.name === 'knowledge' ? 'if' : 'show'"
      >
        <template #tab>
          <span class="tab-label">
            <component :is="icons[tab.icon]" class="tab-icon" :size="15" />
            {{ tab.label }}
            <span v-if="tab.badgeKey && pendingCount != null && pendingCount > 0" class="tab-badge">
              {{ pendingCount > 99 ? '99+' : pendingCount }}
            </span>
          </span>
        </template>
        <template v-if="visited.has(tab.name)">
          <template v-if="tab.name === 'context'">
            <CurrentChapterContextPanel
              v-if="currentChapter"
              :slug="slug"
              :current-chapter="currentChapter"
              :generation-prefs="generationPrefs"
              @jump-tab="openPanel"
            />
            <NarrativeDashboardPanel v-else :slug="slug" />
          </template>
          <ForeshadowLedgerPanel v-else-if="tab.name === 'foreshadow'" :slug="slug" :current-chapter-number="currentChapter?.number ?? null" />
          <div v-else-if="tab.name === 'bible'" class="bible-wrap">
            <button type="button" class="pp-jump" @click="emit('open-checks')">编辑叙事契约 <ArrowUpRight /></button>
            <BiblePanel :slug="slug" />
          </div>
          <WorldbuildingPanel v-else-if="tab.name === 'worldbuilding'" :slug="slug" />
          <KnowledgePanel v-else-if="tab.name === 'knowledge'" :slug="slug" />
          <CharacterDialoguePanel v-else-if="tab.name === 'sandbox'" :slug="slug" :current-chapter-number="currentChapter?.number ?? null" />
          <ManuscriptPropsPanel v-else-if="tab.name === 'props'" :slug="slug" :current-chapter="currentChapter" />
        </template>
      </n-tab-pane>
    </n-tabs>

    <n-drawer v-model:show="showEvolution" width="min(1300px, 96vw)" placement="right">
      <n-drawer-content title="全书脉络" closable :body-content-style="{ height: '100%', padding: 0, overflow: 'hidden' }">
        <StoryEvolutionPanel
          v-if="showEvolution"
          :slug="slug"
          :current-chapter="currentChapter?.number ?? null"
          @open-checks="showEvolution = false; emit('open-checks')"
        />
      </n-drawer-content>
    </n-drawer>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, watch, defineAsyncComponent, type Component } from 'vue'
import {
  PanelRight as PpPanelRight, Context, ThreadLoop, Branch, ArrowUpRight,
  Document, World, ArchiveBooks, People, Briefcase,
} from '@/components/icons'
import { useWorkbenchResources } from '@/composables/useWorkbenchResources'
import type { GenerationPrefsDTO } from '@/api/novel'
import {
  WRITING_TABS, REFERENCE_TABS, resolveTabName,
  tabGroup,
  type TabGroup,
} from '@/constants/workbenchTabs'

const BiblePanel = defineAsyncComponent(() => import('../panels/BiblePanel.vue'))
const ManuscriptPropsPanel = defineAsyncComponent(() => import('./ManuscriptPropsPanel.vue'))
const KnowledgePanel = defineAsyncComponent(() => import('../knowledge/KnowledgePanel.vue'))
const WorldbuildingPanel = defineAsyncComponent(() => import('./WorldbuildingPanel.vue'))
const StoryEvolutionPanel = defineAsyncComponent(() => import('./StoryEvolutionPanel.vue'))
const ForeshadowLedgerPanel = defineAsyncComponent(() => import('./ForeshadowLedgerPanel.vue'))
const CharacterDialoguePanel = defineAsyncComponent(() => import('./CharacterDialoguePanel.vue'))
const CurrentChapterContextPanel = defineAsyncComponent(() => import('./CurrentChapterContextPanel.vue'))
const NarrativeDashboardPanel = defineAsyncComponent(() => import('./NarrativeDashboardPanel.vue'))

const icons: Record<string, Component> = { Context, ThreadLoop, Document, World, ArchiveBooks, People, Briefcase }
const TAB_GROUPS = [
  { value: 'writing', label: '写作支撑', tabs: WRITING_TABS },
  { value: 'reference', label: '作品基础', tabs: REFERENCE_TABS },
] as const

interface Chapter {
  id: number
  number: number
  title: string
  word_count: number
}

interface Props {
  slug: string
  currentPanel?: string
  currentChapter?: Chapter | null
  generationPrefs?: GenerationPrefsDTO | null
}

const props = withDefaults(defineProps<Props>(), {
  currentPanel: 'context',
  currentChapter: null,
  generationPrefs: null,
})

const emit = defineEmits<{
  'update:currentPanel': [panel: string]
  'collapse': []
  'open-checks': []
}>()

const activeGroup = ref<TabGroup>('writing')
const selection = reactive({ writing: 'context', reference: 'bible' })
const visited = reactive(new Set<string>())
const showEvolution = ref(false)
const { pendingCount } = useWorkbenchResources()

function switchGroup(group: TabGroup) {
  openPanel(selection[group])
}

function openPanel(name: string | number) {
  const target = resolveTabName(String(name))
  showEvolution.value = target === 'story-evolution'
  if (!showEvolution.value) {
    activeGroup.value = tabGroup(target)
    selection[activeGroup.value] = target
  }
  const selected = selection[activeGroup.value]
  visited.add(selected)
  if (props.currentPanel !== selected) emit('update:currentPanel', selected)
}

watch(() => props.currentPanel, openPanel, { immediate: true })
defineExpose({ openPanel })
</script>

<style scoped>
.wide-view { display: inline-flex; align-items: center; gap: 3px; justify-content: center; white-space: nowrap; }
.bible-wrap { height: 100%; display: flex; flex-direction: column; }
.bible-wrap > button { align-self: flex-end; padding: 6px 12px; }
.bible-wrap > :last-child { min-height: 0; flex: 1; }
.right-panel {
  container-type: inline-size;
  height: 100%;
  min-height: 0;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: var(--plotpilot-panel-muted);
  border-left: 1px solid var(--plotpilot-split-border);
}

/* 分组切换栏 */
.tab-group-bar {
  display: flex;
  gap: 2px;
  padding: 6px 8px 5px;
  background: var(--app-surface);
  border-bottom: 1px solid var(--plotpilot-split-border);
  flex-shrink: 0;
}

.tab-group-btn {
  flex: 1;
  padding: 4px 0;
  border: none;
  border-radius: 5px;
  background: transparent;
  font-size: var(--font-size-label);
  color: var(--app-text-secondary);
  cursor: pointer;
  transition: background 0.15s, color 0.15s;
}

.tab-group-btn:hover {
  background: var(--plotpilot-panel-muted);
  color: var(--app-text-secondary);
}

.tab-group-btn--active {
  background: var(--plotpilot-panel-muted);
  color: var(--app-text-primary);
  font-weight: var(--font-weight-strong);
}

.tab-collapse-btn {
  flex-shrink: 0;
  width: 32px;
  padding: 4px 0;
  border: none;
  border-radius: 5px;
  background: transparent;
  font-size: var(--font-size-section);
  color: var(--app-text-muted);
  cursor: pointer;
  transition: background 0.15s, color 0.15s;
  margin-left: auto;
}

.tab-collapse-btn:hover {
  background: var(--plotpilot-panel-muted);
  color: var(--app-text-primary);
}

/* Tab 标签内容（图标 + 文字 + badge） */
.tab-label {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.tab-icon {
  opacity: 0.75;
  flex-shrink: 0;
}

@container (max-width: 440px) {
  .tab-icon, .wide-view :deep(svg:first-child) { display: none; }
  .tab-group-btn { font-size: var(--font-size-label); }
}

.tab-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 16px;
  height: 14px;
  padding: 0 4px;
  border-radius: 7px;
  background: var(--color-brand);
  color: #fff;
  font-size: var(--font-size-caption);
  font-weight: var(--font-weight-strong);
  line-height: var(--line-height-single);
}

/* n-tabs 充满剩余空间 */
.settings-tabs {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.settings-tabs :deep(.n-tabs-nav) {
  padding: 0 8px;
  background: var(--app-surface);
  border-bottom: 1px solid var(--plotpilot-split-border);
  overflow-x: auto;
  scrollbar-width: none;
}

.settings-tabs :deep(.n-tabs-nav::-webkit-scrollbar) {
  display: none;
}

.settings-tabs :deep(.n-tabs-content) {
  flex: 1;
  min-height: 0;
  overflow: hidden;
}

.settings-tabs :deep(.n-tabs-content-wrapper) {
  height: 100%;
  overflow: hidden;
}

.settings-tabs :deep(.n-tabs-pane-wrapper) {
  height: 100%;
  overflow: hidden;
}

.settings-tabs :deep(.n-tab-pane) {
  height: 100%;
  overflow: hidden;
}
</style>

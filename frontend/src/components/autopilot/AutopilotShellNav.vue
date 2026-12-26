<template>
  <div class="ap-nav">
    <div class="ap-tabs" role="tablist" aria-label="托管撰稿">
      <button
        v-for="(tab, index) in tabs"
        :id="'ap-tab-' + tab.id"
        :key="tab.id"
        role="tab"
        type="button"
        :aria-controls="'ap-pane-' + tab.id"
        :aria-selected="tab.id === workspace.activeTab"
        :tabindex="tab.id === workspace.activeTab ? 0 : -1"
        @click="workspace.setTab(tab.id)"
        @keydown="navigate($event, index)"
      >
        <component :is="icons[tab.id]" :size="17" />
        {{ tab.label }}
      </button>
    </div>
    <div class="ap-actions">
      <slot />
      <button class="pp-button" type="button" @click="workspace.openMonitor">
        <Route :size="16" />运行详情
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { Activity, Helm, Review, Route } from '@/components/icons'
import { AUTOPILOT_WORKSPACE_TABS as tabs, useAutopilotWorkspaceStore } from '@/stores/autopilotWorkspaceStore'

const workspace = useAutopilotWorkspaceStore()
const icons = { cockpit: Helm, governance: Review, dashboard: Activity }

function navigate(event: KeyboardEvent, index: number) {
  const count = tabs.length
  const positions: Record<string, number> = {
    Home: 0, End: count - 1, ArrowLeft: (index + count - 1) % count, ArrowRight: (index + 1) % count,
  }
  const target = tabs[positions[event.key]]
  if (!target) return
  event.preventDefault()
  workspace.setTab(target.id)
  document.getElementById('ap-tab-' + target.id)?.focus()
}
</script>

<style scoped>
.ap-nav, .ap-tabs, .ap-actions, [role="tab"] {
  display: flex;
  align-items: center;
  gap: 6px;
}
.ap-nav {
  flex-wrap: wrap;
  justify-content: space-between;
  padding: 0 16px;
  border-bottom: 1px solid var(--app-border);
  background: var(--app-surface);
}
.ap-actions { margin: 6px 0 6px auto; }
.ap-tabs { gap: clamp(6px, 2cqw, 24px); }
[role="tab"] {
  padding: 14px 4px 12px;
  white-space: nowrap;
  color: var(--app-text-secondary);
  border: 0;
  border-bottom: 2px solid transparent;
  background: transparent;
  font: inherit;
  font-weight: var(--font-weight-medium);
  cursor: pointer;
}
[role="tab"]:hover, [role="tab"][aria-selected="true"] { color: var(--color-brand); }
[role="tab"][aria-selected="true"] { border-bottom-color: currentColor; }
[role="tab"]:focus-visible { outline-offset: -3px; }
@container (max-width: 550px) {
  .ap-nav { padding: 0 10px; gap: 0; }
  [role="tab"] { font-size: var(--font-size-label); padding-inline: 1px; }
  [role="tab"] :deep(svg) { display: none; }
}
</style>

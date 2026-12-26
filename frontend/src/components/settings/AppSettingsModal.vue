<template>
  <n-modal v-model:show="visible" preset="card" title="应用设置" class="settings-modal"
    :style="{ width: 'min(1180px, 96vw)', height: 'min(810px, 90dvh)' }"
    :content-style="{ padding: '0', minHeight: '0', overflow: 'hidden' }"
    :bordered="false" :mask-closable="false" :segmented="{ content: 'soft' }">
    <div class="settings-shell">
      <nav aria-label="设置分类">
        <button v-for="section in sections" :key="section.id" class="pp-nav"
          :aria-current="activeSectionId === section.id ? 'page' : undefined"
          @click="activeSectionId = section.id">
          <component :is="section.icon" />{{ section.label }}
        </button>
      </nav>
      <div v-if="active" class="settings-body" :key="active.id">
        <header><h2>{{ active.label }}</h2><p>{{ active.description }}</p></header>
        <component :is="panels[active.id]" />
      </div>
    </div>
  </n-modal>
</template>

<script setup lang="ts">
import { computed, defineAsyncComponent, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { useAppSettingsShellStore } from '@/stores/appSettingsShellStore'
import {
  DEFAULT_SETTINGS_SECTION_ID,
  getAppSettingsSections,
  isRegisteredSettingsSectionId,
} from '@/settings/registry'

const shell = useAppSettingsShellStore()
const { visible, activeSectionId } = storeToRefs(shell)

const sections = getAppSettingsSections()

const panels = Object.fromEntries(
  sections.map((s) => [s.id, defineAsyncComponent(s.component)]),
)

watch(visible, (v) => {
  if (v && !isRegisteredSettingsSectionId(activeSectionId.value)) {
    activeSectionId.value = DEFAULT_SETTINGS_SECTION_ID
  }
})
const active = computed(() => sections.find(section => section.id === activeSectionId.value))
</script>

<style scoped>
.settings-shell { display: grid; grid-template-columns: 178px minmax(0, 1fr); height: 100%; min-height: 0 }
nav { background: var(--app-surface-subtle); padding: 20px 11px; border-right: 1px solid var(--app-divider); overflow: auto }
.pp-nav { margin-bottom: 5px }
.settings-body { padding: 22px 26px 30px; overflow: auto; min-width: 0; overscroll-behavior: contain; scrollbar-gutter: stable }
header { margin-bottom: 21px }
header h2 { margin: 0; font-size: var(--font-size-title) }
header p { margin-top: 4px; color: var(--app-text-muted); font-size: var(--font-size-label) }
@media(max-width: 780px) {
  .settings-shell { grid-template-columns: minmax(0, 1fr); grid-template-rows: auto minmax(0, 1fr) }
  nav { display:flex; padding:8px; border-right:0; border-bottom:1px solid var(--app-divider) }
  .pp-nav { width:auto; flex:none; margin:0 }
  .settings-body { padding:16px }
}
</style>

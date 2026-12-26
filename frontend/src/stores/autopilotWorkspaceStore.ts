import { defineStore } from 'pinia'
import { ref } from 'vue'

export const AUTOPILOT_WORKSPACE_TABS = [
  { id: 'cockpit', label: '托管进度' },
  { id: 'governance', label: '剧情检查' },
  { id: 'dashboard', label: '写作质量' },
] as const

export type AutopilotWorkspaceTab = typeof AUTOPILOT_WORKSPACE_TABS[number]['id']
export type AutopilotOperationsSubview = 'monitor' | 'dag' | 'protection'

export const useAutopilotWorkspaceStore = defineStore('autopilotWorkspace', () => {
  const activeTab = ref<AutopilotWorkspaceTab>('cockpit')
  const operationsOpen = ref(false)
  const operationsSubview = ref<AutopilotOperationsSubview>('monitor')

  function setTab(tab: AutopilotWorkspaceTab) {
    activeTab.value = tab
  }

  function openOperations(view: AutopilotOperationsSubview) {
    operationsSubview.value = view
    operationsOpen.value = true
  }

  return {
    activeTab, operationsOpen, operationsSubview, setTab,
    openMonitor: () => openOperations('monitor'),
    openDag: () => openOperations('dag'),
  }
})

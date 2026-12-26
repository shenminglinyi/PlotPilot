<template>
  <div class="ap-metrics">
    <header class="ap-metrics__head">
      <h2 class="ap-metrics__title">张力与文风</h2>
      <button class="pp-button" type="button" @click="openSettingsPanel('foreshadow')">
        <ThreadLoop :size="16" /> 伏笔{{ pendingCount == null ? '' : ' · ' + pendingCount + ' 待兑现' }} <ArrowUpRight />
      </button>
    </header>

    <div class="ap-metrics__stack">
      <section class="ap-metrics__hero" aria-label="张力曲线">
        <TensionChart
          ref="tensionChartRef"
          :novel-id="novelId"
          :refresh-key="refreshKey"
        />
      </section>

      <VoiceDriftIndicator :novel-id="novelId" :refresh-key="refreshKey" />
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useWorkbenchDeskTickReload } from '@/composables/useWorkbenchNarrativeSync'
import { useWorkbenchResources } from '@/composables/useWorkbenchResources'
import { ArrowUpRight, ThreadLoop } from '@/components/icons'
import { openSettingsPanel } from '@/workbench/deskEvents'
import TensionChart from './TensionChart.vue'
import VoiceDriftIndicator from './VoiceDriftIndicator.vue'

const { pendingCount } = useWorkbenchResources()
defineProps<{ novelId: string }>()
const refreshKey = ref(0)
const tensionChartRef = ref<InstanceType<typeof TensionChart> | null>(null)

function bumpRefresh() { refreshKey.value++ }
useWorkbenchDeskTickReload(bumpRefresh)
defineExpose({ bumpRefresh, relayoutTension: () => tensionChartRef.value?.relayout() })
</script>

<style scoped>
.ap-metrics {
  height: 100%;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: var(--app-surface-subtle);
}

.ap-metrics__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
  flex-shrink: 0;
  margin: 14px 16px 0;
  padding-bottom: 4px;
}

.ap-metrics__title {
  margin: 0;
  font-size: var(--font-size-section);
  font-weight: var(--font-weight-strong);
  color: var(--app-text-primary);
  letter-spacing: var(--tracking-title);
}

.ap-metrics__stack {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 14px 16px 20px;
  overflow-y: auto;
}

.ap-metrics__hero {
  flex: 0 0 auto;
  min-height: clamp(220px, 34vh, 420px);
  display: flex;
  flex-direction: column;
}

</style>

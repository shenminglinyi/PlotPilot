<template>
  <section class="voice-report" aria-label="文风变化">
    <header>
      <InkNib :size="18" />
      <strong>文风相似度</strong>
      <n-tag v-if="latest && !failed" size="small" :type="alertType" :bordered="false">
        {{ report?.drift_alert ? '持续偏离' : belowThreshold ? '最新章低于阈值' : '最新章达到阈值' }}
      </n-tag>
      <n-button size="small" quaternary :loading="loading" aria-label="刷新文风报告" @click="load">
        <Refresh :size="16" />
      </n-button>
    </header>
    <p v-if="failed">读取文风报告失败，请刷新重试。</p>
    <p v-else-if="!latest">{{ loading ? '正在读取文风报告…' : '暂无文风评分。建立文风基准并完成章节评分后，这里将显示各章与基准的相似度。' }}</p>
    <template v-else-if="report">
      <p>连续 {{ report.alert_consecutive }} 章低于 {{ percent(report.alert_threshold) }} 时会触发提醒。</p>
      <div v-for="score in recent" :key="score.chapter_number" class="voice-row">
        <span>第 {{ score.chapter_number }} 章</span>
        <n-progress type="line" :percentage="score.similarity_score * 100" :show-indicator="false"
          :color="score.similarity_score < report.alert_threshold ? 'var(--color-warning)' : 'var(--color-brand)'" />
        <strong>{{ percent(score.similarity_score) }}</strong>
      </div>
      <n-collapse v-if="report.scores.length > recent.length">
        <n-collapse-item title="历史评分" name="scores">
          <n-virtual-list :items="history" :item-size="36" style="max-height: 270px">
            <template #default="{ item }">
              <div class="voice-row">第 {{ item.chapter_number }} 章 · {{ percent(item.similarity_score) }}</div>
            </template>
          </n-virtual-list>
        </n-collapse-item>
      </n-collapse>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, shallowRef, ref, watch } from 'vue'
import { NVirtualList } from 'naive-ui'
import { InkNib, Refresh } from '@/components/icons'
import { monitorApi, type VoiceDriftReport } from '@/api/monitor'

const props = defineProps<{ novelId: string; refreshKey: number }>()
const report = shallowRef<VoiceDriftReport | null>(null)
const loading = ref(false)
const failed = ref(false)
const scores = computed(() => [...(report.value?.scores ?? [])].sort((a, b) => b.chapter_number - a.chapter_number))
const latest = computed(() => scores.value[0])
const recent = computed(() => scores.value.slice(0, 5))
const history = computed(() => scores.value.slice(5).map(score => ({ ...score, key: score.chapter_number })))
const belowThreshold = computed(() => !!latest.value && !!report.value && latest.value.similarity_score < report.value.alert_threshold)
const alertType = computed(() => report.value?.drift_alert ? 'error' : belowThreshold.value ? 'warning' : 'success')
const percent = (value: number) => Math.round(value * 1000) / 10 + '%'

let revision = 0
async function load() {
  const request = ++revision
  loading.value = true
  failed.value = false
  try {
    const data = await monitorApi.getVoiceDrift(props.novelId)
    if (revision === request) report.value = data
  } catch {
    if (revision === request) failed.value = true
  } finally {
    if (revision === request) loading.value = false
  }
}

watch(() => [props.novelId, props.refreshKey], load, { immediate: true })
</script>

<style scoped>
.voice-report {
  padding: 16px 20px;
  border: 1px solid var(--app-border);
  border-radius: 12px;
  background: var(--app-surface);
  color: var(--app-text-primary);
}
header, .voice-row { display: flex; align-items: center; gap: 10px; }
header .n-button { margin-left: auto; }
p { margin: 10px 0; color: var(--app-text-secondary); line-height: var(--line-height-body); }
.voice-row { height: 36px; font-variant-numeric: tabular-nums; white-space: nowrap; }
.voice-row strong { width: 4.5em; flex: none; text-align: right; }
.voice-row .n-progress { flex: 1; }
</style>

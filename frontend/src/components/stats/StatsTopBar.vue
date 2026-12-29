<template>
  <header class="stats-top-bar">
    <div class="topbar-left">
      <button class="pp-link" aria-label="返回作品列表" title="返回作品列表" @click="$router.push('/')">
        <BrandMark :size="31" />
      </button>
      <GlobalLLMEntryButton ref="llmRef" appearance="topbar" />
      <PromptPlazaEntryButton ref="plazaRef" appearance="topbar" />
      <n-dropdown trigger="click" placement="bottom-start" :options="aiToolsOptions" @select="handleAiToolSelect">
        <button class="pp-button"><Pilot />AI 工具<ChevronDown :size="14" /></button>
      </n-dropdown>
    </div>
    <strong v-if="focus" class="focus-title">{{ bookTitle || slug }}</strong>
    <div v-else class="topbar-center">
      <n-spin v-if="loading" size="small" />
      <button v-else-if="error" class="pp-button" @click="retryLoad" :title="error"><Refresh />统计加载失败，重试</button>
      <template v-else>
        <div v-for="stat in stats" :key="stat.key" class="stat" :title="stat.tooltip">
          <small>{{ stat.label }}</small><strong>{{ stat.value }}</strong>
        </div>
      </template>
    </div>
    <div class="top-bar-actions">
      <router-link v-if="!focus" class="pp-link" :to="{ path: '/play', query: { book: slug, chapter: chapterNumber || undefined } }"
        title="从作品入戏" aria-label="从作品入戏"><DramaMask /></router-link>
      <router-link v-if="!focus" class="pp-link" :to="{ path: '/plugins/character-candidates', query: { project: slug, chapter: chapterNumber || undefined } }"
        title="人物候选（实验）" aria-label="人物候选（实验）"><People /></router-link>
      <button class="pp-button focus" :aria-pressed="focus" :title="focus ? '退出专注写作' : '专注写作'" @click="$emit('focus')">
        <Focus />{{ focus ? '退出专注' : '专注写作' }}
      </button>
      <n-dropdown trigger="click" placement="bottom-end" :options="exportOptions" @select="handleExport">
        <button class="pp-link" aria-label="导出作品" title="导出作品"><Download /></button>
      </n-dropdown>
      <button class="pp-link" title="应用设置" aria-label="打开设置" @click="$emit('open-settings')"><Settings /></button>
    </div>
  </header>
</template>

<script setup lang="ts">
import { computed, h, watch, ref } from 'vue'
import { NSpin, NDropdown, useMessage } from 'naive-ui'
import { useStatsStore } from '@/stores/statsStore'
import { novelApi } from '@/api/novel'
import GlobalLLMEntryButton from '@/components/global/GlobalLLMEntryButton.vue'
import PromptPlazaEntryButton from '@/components/global/PromptPlazaEntryButton.vue'

import { DramaMask, People, Refresh, Download, Settings, Focus, Pilot, ChevronDown, Prompt, Draft, BookOpen, Quill, Clipboard } from '@/components/icons'
import BrandMark from '@/components/brand/BrandMark.vue'

const props = defineProps<{
  focus: boolean
  chapterNumber?: number | null
  bookTitle?: string
  slug: string
}>()

defineEmits<{
  'open-settings': []
  focus: []
}>()

const message = useMessage()

const llmRef = ref<InstanceType<typeof GlobalLLMEntryButton> | null>(null)
const plazaRef = ref<InstanceType<typeof PromptPlazaEntryButton> | null>(null)
const aiToolsOptions = [
  { label: 'AI 控制台', key: 'llm', icon: () => h(Pilot) },
  { label: '我的工具 · 提示词库', key: 'plaza', icon: () => h(Prompt) },
]

function handleAiToolSelect(key: string) {
  if (key === 'llm') llmRef.value?.open()
  if (key === 'plaza') plazaRef.value?.open()
}

const exportOptions = [
  { label: 'EPUB 电子书', key: 'epub', icon: () => h(BookOpen) },
  { label: 'PDF 文档', key: 'pdf', icon: () => h(Draft) },
  { label: 'DOCX 文档', key: 'docx', icon: () => h(Quill) },
  { label: 'Markdown', key: 'markdown', icon: () => h(Clipboard) },
]

async function handleExport(format: string) {
  try {
    message.info(`开始导出为 ${format} 格式...`)
    const blob = await novelApi.exportNovel(props.slug, format)
    
    // 创建下载链接
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `novel-${props.slug}.${format}`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
    
    message.success(`导出 ${format} 格式成功！`)
  } catch (error) {
    console.error('导出失败:', error)
    message.error('导出失败，请稍后重试')
  }
}

const statsStore = useStatsStore()

// Constants
const DECIMAL_PRECISION = 1
const MS_PER_DAY = 1000 * 60 * 60 * 24
const DAYS_THRESHOLD = 7

// State
const loading = ref(false)
const error = ref<string | null>(null)

// Fix: Remove .value before function call
const bookStats = computed(() => statsStore.getBookStats(props.slug))

const stats = computed(() => {
  if (!bookStats.value) return []

  const s = bookStats.value

  const totalWords = Number(s.total_words ?? 0)
  const avgWords = Number(s.avg_chapter_words ?? 0)
  const done = Number(s.completed_chapters ?? 0)
  const total = Number(s.total_chapters ?? 0)
  const apiRate = Number(s.completion_rate ?? 0)
  const plannedCompletionRate = total > 0
    ? Math.min(100, Math.max(0, done / total * 100))
    : Math.min(100, Math.max(0, apiRate <= 1 ? apiRate * 100 : apiRate))

  const formattedWords = totalWords.toLocaleString()
  const formattedCompletionRate = plannedCompletionRate.toFixed(DECIMAL_PRECISION)
  const formattedAvgWords = avgWords.toLocaleString()

  return [
    {
      key: 'words',
      label: '总字数',
      value: formattedWords,
      tooltip: `当前书籍共 ${formattedWords} 字`
    },
    {
      key: 'chapters',
      label: '已收稿 / 规划',
      value: `${done}/${total}`,
      tooltip: `当前规划 ${total} 章，其中 ${done} 章已收稿`
    },
    {
      key: 'completion',
      label: '规划收稿率',
      value: `${formattedCompletionRate}%`,
      tooltip: `已收稿章节 ÷ 当前规划章节：${done}/${total}`
    },
    {
      key: 'avg',
      label: '平均字数',
      value: formattedAvgWords,
      tooltip: `每章平均 ${formattedAvgWords} 字`
    },
    {
      key: 'updated',
      label: '最后更新',
      value: formatDate(s.last_updated),
      tooltip: `最后更新时间：${s.last_updated}`
    }
  ]
})

function formatStatsError(err: unknown): string {
  if (err && typeof err === 'object' && 'response' in err) {
    const data = (err as { response?: { data?: { detail?: unknown } } }).response?.data
    const d = data?.detail
    if (typeof d === 'string') return d
    if (Array.isArray(d)) {
      return d
        .map((x: { msg?: string }) => (typeof x?.msg === 'string' ? x.msg : JSON.stringify(x)))
        .join('; ')
    }
  }
  if (err instanceof Error) return err.message
  return String(err)
}

function formatDate(dateStr: string | undefined): string {
  if (!dateStr) return '—'
  try {
    const date = new Date(dateStr)
    const now = new Date()
    const diffMs = now.getTime() - date.getTime()
    const diffDays = Math.floor(diffMs / MS_PER_DAY)

    if (diffDays === 0) {
      return '今天'
    } else if (diffDays === 1) {
      return '昨天'
    } else if (diffDays < DAYS_THRESHOLD) {
      return `${diffDays}天前`
    } else {
      return date.toLocaleDateString('zh-CN', { month: 'short', day: 'numeric' })
    }
  } catch {
    return dateStr
  }
}

async function loadStats() {
  loading.value = true
  error.value = null
  try {
    await statsStore.loadBookStats(props.slug)
  } catch (err) {
    console.error('Failed to load book stats:', err)
    error.value = `加载统计数据失败：${formatStatsError(err)}`
  } finally {
    loading.value = false
  }
}

async function retryLoad() {
  await loadStats()
}

watch(() => props.slug, loadStats, { immediate: true })
</script>

<style scoped>
.stats-top-bar {
  min-height: var(--plotpilot-topbar-height); background: var(--app-surface);
  border-bottom: 1px solid var(--app-border); display:flex; align-items:center;
  justify-content:space-between; gap:16px; padding: 8px var(--plotpilot-topbar-padding-x);
}
.topbar-left,.top-bar-actions,.topbar-center,.stat { display:flex; align-items:center; gap:6px }
.focus-title { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; font-weight: var(--font-weight-strong) }
.topbar-left, .top-bar-actions { flex-shrink: 0 }
.topbar-center { gap: clamp(12px,1.6vw,32px); font-variant-numeric: tabular-nums }
.stat { gap:8px; white-space:nowrap }
.stat small { color: var(--app-text-muted); font-size: var(--font-size-caption) }
.stat strong { font-size: var(--font-size-body); font-weight:var(--font-weight-strong) }
.focus { font-size:var(--font-size-label) }
.focus[aria-pressed=true] { color:var(--color-brand); background:var(--pp-selected) }
@media(max-width:1350px) { .stat:nth-child(n+4) { display:none } }
@media(max-width:1080px) { .stat:nth-child(n+3) { display:none } }
@media(max-width:850px) { .topbar-center { display:none } }
@media(max-width:520px) { .stats-top-bar { padding:6px; gap:4px } .pp-button { padding-inline:4px } .topbar-left,.top-bar-actions { gap:0 } }
</style>

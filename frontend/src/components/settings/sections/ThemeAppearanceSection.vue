<template>
  <div class="theme-section">

    <!-- ── 主题模式 ───────────────────────────────── -->
    <div class="section-group">
      <div class="group-header">
        <span class="group-title">配色主题</span>
        <span class="group-hint">立即生效并自动保存</span>
      </div>
      <div class="theme-grid">
        <button type="button" :aria-pressed="themeStore.mode === option.value"
          v-for="option in themeOptions"
          :key="option.value"
          class="theme-tile"
          :class="{ active: themeStore.mode === option.value }"
          :data-mode="option.value"
          @click="handleThemeChange(option.value)"
        >
          <!-- 缩略预览 -->
          <div class="tile-preview" :class="option.previewClass">
            <div class="tile-preview-bar">
              <span class="tile-dot"></span>
              <span class="tile-dot"></span>
              <span class="tile-dot"></span>
            </div>
            <div class="tile-preview-lines">
              <div class="tile-line w-full"></div>
              <div class="tile-line w-3/4"></div>
              <div class="tile-line w-1/2"></div>
            </div>
          </div>
          <div class="tile-meta">
            <component :is="option.icon" class="tile-icon" :size="17" />
            <span class="tile-name">{{ option.label }}</span>
            <PpCircleCheck v-if="themeStore.mode === option.value" class="tile-check" :size="18" />
          </div>
        </button>
      </div>
    </div>

    <div class="section-group">
      <div class="group-header">
        <span class="group-title">界面字号</span>
        <span class="group-hint">悬停预览，点击保存</span>
      </div>
      <div class="size-cards" role="group" aria-label="界面字号">
        <button
          v-for="opt in FONT_SIZE_PRESETS"
          :key="opt.value"
          type="button"
          class="size-card"
          :aria-pressed="fontSizeStore.preset === opt.value"
          @mouseenter="hoverPreset = opt.value"
          @mouseleave="hoverPreset = null"
          @focus="hoverPreset = opt.value"
          @blur="hoverPreset = null"
          @click="fontSizeStore.setPreset(opt.value)"
        >
          <span aria-hidden="true" :data-font-size="opt.value">文 Aa</span>
          {{ opt.label }}
        </button>
      </div>
    </div>

    <div class="section-group">
      <div class="group-header">
        <span class="group-title">小说正文</span>
        <span class="group-hint">用于写作和章节预览</span>
      </div>
      <div class="reading-options">
        <label>字号
          <select v-model="size">
            <option :value="null">跟随界面</option>
            <option v-for="px in readingSizes" :key="px" :value="px">{{ px }} px</option>
          </select>
        </label>
        <label>行距
          <select v-model="spacing">
            <option value="compact">紧凑</option>
            <option value="normal">标准</option>
            <option value="relaxed">宽松</option>
          </select>
        </label>
      </div>
      <div class="size-preview-box" :data-font-size="effectivePreset">
        <div class="preview-header">
          <strong>第十二章　夜航</strong>
          <span>1,286 字</span>
        </div>
        <p>窗外最后一盏灯熄灭时，远处传来一声汽笛。她合上笔记本，终于看见了那座岛。</p>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { CircleCheck as PpCircleCheck, Display as PpDisplay, Flame as PpFlame, Moon as PpMoon, Sun as PpSun } from '@/components/icons'
import { computed, ref } from 'vue'
import { useMessage } from 'naive-ui'
import { useThemeStore, type ThemeMode } from '@/stores/themeStore'
import { useFontSizeStore } from '@/stores/fontSizeStore'
import { FONT_SIZE_PRESETS, readingSizes, type FontSizePreset, type ManuscriptStyle } from '@/design/typography'

const message = useMessage()
const themeStore = useThemeStore()
const fontSizeStore = useFontSizeStore()

const hoverPreset = ref<FontSizePreset | null>(null)

const effectivePreset = computed(() => hoverPreset.value ?? fontSizeStore.preset)

function manuscriptOption<K extends keyof ManuscriptStyle>(key: K) {
  return computed({
    get: () => fontSizeStore.manuscript[key],
    set: (value: ManuscriptStyle[K]) => fontSizeStore.setManuscript({ [key]: value }),
  })
}

const size = manuscriptOption('size')
const spacing = manuscriptOption('spacing')

const themeOptions = computed(() => [
  {
    value: 'light' as ThemeMode,
    label: '浅色',
    previewClass: 'prev-light',
    icon: PpSun,
  },
  {
    value: 'dark' as ThemeMode,
    label: '深色',
    previewClass: 'prev-dark',
    icon: PpMoon,
  },
  {
    value: 'anchor' as ThemeMode,
    label: '黑金',
    previewClass: 'prev-anchor',
    icon: PpFlame,
  },
  {
    value: 'auto' as ThemeMode,
    label: '跟随系统',
    previewClass: 'prev-auto',
    icon: PpDisplay,
  },
])

function handleThemeChange(newMode: ThemeMode) {
  const opt = themeOptions.value.find((o) => o.value === newMode)
  const label = opt?.label ?? newMode
  const applyTheme = () => { themeStore.setTheme(newMode) }
  if ('startViewTransition' in document) {
    ;(document as Document & { startViewTransition: (cb: () => void) => void })
      .startViewTransition(applyTheme)
  } else {
    const root = (document as Document).documentElement as HTMLElement
    root.classList.add('theme-transitioning')
    applyTheme()
    setTimeout(() => root.classList.remove('theme-transitioning'), 360)
  }
  message.success(`已切换到${label}主题`)
}
</script>

<style scoped>
.theme-section {
  container-type: inline-size;
  display: flex;
  flex-direction: column;
  gap: 1.75rem;
}

/* ── 分组 ── */
.section-group {
  display: flex;
  flex-direction: column;
  gap: 0.875rem;
}

.group-header {
  flex-wrap: wrap;
  display: flex;
  align-items: baseline;
  gap: 0.625rem;
}

.group-title {
  font: var(--type-section);
  color: var(--app-text-primary);
}

.group-hint {
  font: var(--type-caption);
  color: var(--app-text-muted);
}

.theme-grid, .size-cards, .reading-options {
  display: grid;
  gap: 0.625rem;
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.theme-tile {
  color: var(--app-text-primary);
  padding: 0;
  text-align: left;
  border-radius: 0.875rem;
  border: 1.5px solid var(--app-border, #e2e8f0);
  overflow: hidden;
  cursor: pointer;
  transition: border-color 0.18s ease, box-shadow 0.18s ease, transform 0.18s ease;
  background: var(--app-surface);
}

.theme-tile:hover {
  border-color: var(--color-brand);
  box-shadow: 0 3px 12px rgba(79, 70, 229, 0.1);
  transform: translateY(-1px);
}

.theme-tile.active {
  border-color: var(--color-brand, #2563eb);
  box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.1), 0 3px 12px rgba(37, 99, 235, 0.12);
}

.theme-tile.active[data-mode='anchor'] {
  border-color: var(--color-gold, #d4a843);
  box-shadow: 0 0 0 3px rgba(212, 168, 67, 0.12), 0 3px 12px rgba(212, 168, 67, 0.15);
}

/* 缩略预览 */
.tile-preview {
  height: 4rem;
  padding: 0.5rem 0.625rem;
  display: flex;
  flex-direction: column;
  gap: 0.375rem;
  transition: background 0.3s ease;
}

.prev-light  { background: #f8fafc; }
.prev-dark   { background: #0d1120; }
.prev-anchor { background: linear-gradient(135deg, #0d0e14, #12141c); }
.prev-auto   { background: linear-gradient(135deg, #f8fafc 50%, #0d1120 50%); }

.tile-preview-bar {
  display: flex;
  gap: 0.25rem;
}

.tile-dot {
  width: 0.375rem;
  height: 0.375rem;
  border-radius: 50%;
}

.prev-light  .tile-dot { background: #cbd5e1; }
.prev-dark   .tile-dot { background: #334155; }
.prev-anchor .tile-dot { background: rgba(212, 168, 67, 0.35); }
.prev-auto   .tile-dot { background: #94a3b8; }

.tile-preview-lines {
  display: flex;
  flex-direction: column;
  gap: 0.3rem;
}

.tile-line {
  height: 0.3rem;
  border-radius: 0.2rem;
}

.w-full { width: 100%; }
.w-3\/4  { width: 75%; }
.w-1\/2  { width: 50%; }

.prev-light  .tile-line { background: #e2e8f0; }
.prev-dark   .tile-line { background: #1e293b; }
.prev-anchor .tile-line { background: rgba(212, 168, 67, 0.18); }
.prev-auto   .tile-line { background: #cbd5e1; }

/* 底部标签区 */
.tile-meta {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  padding: 0.44rem 0.625rem 0.56rem;
  border-top: 1px solid var(--app-border, #e2e8f0);
}

.tile-icon {
  display: flex;
  align-items: center;
  flex-shrink: 0;
}

.tile-name {
  flex: 1;
  font-size: var(--font-size-label);
  font-weight: var(--font-weight-strong);
  color: var(--app-text-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.tile-check {
  flex-shrink: 0;
  color: var(--color-brand, #2563eb);
}

.theme-tile.active[data-mode='anchor'] .tile-check {
  color: var(--color-gold, #d4a843);
}

.size-card, .reading-options select {
  font: var(--type-label);
  cursor: pointer;
  border: 1px solid var(--app-border);
  border-radius: 0.625rem;
  background: var(--app-surface);
  color: var(--app-text-primary);
  padding: 0.5rem 0.75rem;
}

.size-card {
  display: flex;
  align-items: baseline;
  justify-content: center;
  gap: 0.5rem;
  flex-wrap: wrap;
  color: var(--app-text-secondary);
}
.size-card span { font: var(--type-title); }
.size-card:hover, .reading-options select:hover { border-color: var(--color-brand); }
.size-card[aria-pressed="true"] {
  color: var(--color-brand);
  background: var(--color-brand-light);
  border-color: currentColor;
}

.reading-options { grid-template-columns: repeat(auto-fit, minmax(min(9rem, 100%), 1fr)); }
.reading-options label { font: var(--type-label); color: var(--app-text-secondary); }
.reading-options select { display: block; width: 100%; margin-top: 0.375rem; font: var(--type-body); }
.size-preview-box {
  padding: 1rem 1.25rem;
  background: var(--app-surface-subtle);
  border-radius: 0.75rem;
  color: var(--app-text-primary);
}
.preview-header {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  flex-wrap: wrap;
  border-bottom: 1px solid var(--app-divider);
  padding-bottom: 0.625rem;
}
.preview-header strong { font: var(--type-section); }
.preview-header span { font: var(--type-caption); color: var(--app-text-secondary); }
.size-preview-box p { font: var(--type-manuscript); letter-spacing: var(--tracking-prose); margin: 0.625rem 0 0; }

@container (max-width: 38rem) {
  .theme-grid, .size-cards { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
</style>

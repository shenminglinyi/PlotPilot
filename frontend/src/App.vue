<script setup lang="ts">
import { computed, watchEffect } from 'vue'
import { NConfigProvider, NMessageProvider, NDialogProvider, zhCN, dateZhCN, darkTheme } from 'naive-ui'
import AppSettingsModal from './components/settings/AppSettingsModal.vue'
import { thinkingStreams } from './api/generationStream'
import AppUpdateChecker from './components/global/AppUpdateChecker.vue'
import AIInvocationReviewPanel from './components/ai-invocation/AIInvocationReviewPanel.vue'
import { featureFlags } from './config/features'
import type { GlobalThemeOverrides } from 'naive-ui'
import { useThemeStore } from './stores/themeStore'
import { useFontSizeStore } from './stores/fontSizeStore'
import { naiveShapeOverrides, uiProviderProps } from './design/naiveTheme'

const themeStore = useThemeStore()
const fontSizeStore = useFontSizeStore()

// Naive UI performs colour arithmetic. Resolve the active CSS palette only
// when switching themes, so the editor and the UI library share one source.
const palette = computed(() => {
  const mode = themeStore.isAnchor ? 'anchor' : themeStore.isDark ? 'dark' : 'light'
  const css = getComputedStyle(document.documentElement)
  const token = (key: string) => css.getPropertyValue('--' + key).trim()
  return {
    mode, primary: token('color-brand'), primaryHover: token('color-brand-hover'),
    primaryPressed: token('color-brand-pressed'), primarySuppl: token('color-brand-suppl'),
    text1: token('app-text-primary'), text2: token('app-text-secondary'), text3: token('app-text-muted'),
    border: token('app-border'), divider: token('app-divider'), surface: token('app-surface'),
    tableStriped: token('app-surface-subtle'), tableHover: token('color-brand-light'),
    inputBg: token('app-input-bg'), drawerBg: token('app-page-bg'),
  }
})

const themeOverrides = computed<GlobalThemeOverrides>(() => {
  const p = palette.value
  const shape = naiveShapeOverrides(fontSizeStore.metrics)
  return {
    ...shape,
    common: {
      ...shape.common,
      primaryColor:        p.primary,
      primaryColorHover:   p.primaryHover,
      primaryColorPressed: p.primaryPressed,
      primaryColorSuppl:   p.primarySuppl,
      bodyColor:           p.drawerBg,
      textColor1:          p.text1,
      textColor2:          p.text2,
      textColor3:          p.text3,
      borderColor:         p.border,
      dividerColor:        p.divider,
      cardColor:           p.surface,
      modalColor:          p.surface,
      popoverColor:        p.surface,
      tableColor:          p.surface,
      tableColorStriped:   p.tableStriped,
      tableColorHover:     p.tableHover,
      tableHeaderColor:    p.surface,
    },
    Select: {
      peers: {
        InternalSelection: {
          color:       p.inputBg,
          borderActive: '1px solid ' + p.primary,
          borderFocus:  '1px solid ' + p.primary,
        },
      },
    },
    Drawer: { ...shape.Drawer, color: p.drawerBg },
    Tabs: {
      ...shape.Tabs,
      tabTextColorActiveLine: p.primary,
      tabTextColorHoverLine:  p.text2,
      barColor:               p.primary,
    },
    Switch: { railColorActive: p.primary },
    Alert:  { ...shape.Alert, color: p.surface },
    Form:   { ...shape.Form, labelTextColorTop: p.text2 },
  }
})

watchEffect(() => {
  uiProviderProps.value = {
    locale: zhCN,
    dateLocale: dateZhCN,
    theme: themeStore.isDark ? darkTheme : undefined,
    themeOverrides: themeOverrides.value,
  }
})
</script>

<template>
  <n-config-provider v-bind="uiProviderProps">
    <n-message-provider>
      <n-dialog-provider>
        <router-view v-slot="{ Component }">
          <transition name="app-fade" mode="out-in">
            <component :is="Component" />
          </transition>
        </router-view>
        <AIInvocationReviewPanel v-if="featureFlags.aiInvocationDebug" />
        <AppSettingsModal />
        <AppUpdateChecker />
        <Teleport to="body">
          <div v-if="thinkingStreams.size" role="status" class="thinking-indicator">
            <span aria-hidden="true">✦</span> 模型思考中{{ thinkingStreams.size > 1 ? ' × ' + thinkingStreams.size : '' }}
          </div>
        </Teleport>
      </n-dialog-provider>
    </n-message-provider>
  </n-config-provider>
</template>

<style>
.app-fade-enter-active,
.app-fade-leave-active {
  transition: opacity 0.2s ease, transform 0.2s ease;
}
.app-fade-enter-from {
  opacity: 0;
  transform: translateY(6px);
}
.app-fade-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}
</style>

<style scoped>
.thinking-indicator {
  position:fixed; right:20px; bottom:20px; z-index:10000; pointer-events:none;
  display:flex; align-items:center; gap:8px; padding:9px 15px; border-radius:20px;
  background:var(--app-surface); color:var(--app-text-primary); border:1px solid var(--app-border);
  font-size:var(--font-size-label); box-shadow:0 4px 18px #14254b18;
}
.thinking-indicator span { color:var(--color-brand) }
</style>

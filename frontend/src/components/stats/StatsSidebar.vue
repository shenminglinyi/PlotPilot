<template>
  <aside class="library-rail" :class="{ compact: collapsed }" aria-label="主导航">
    <div class="identity">
      <BrandMark :size="38" />
      <strong class="pp-wordmark">PlotPilot<small>墨枢</small></strong>
      <button class="pp-link toggle" :aria-label="collapsed ? '展开侧栏' : '收起侧栏'" :aria-expanded="!collapsed" @click="toggle">
        <ExpandLeft v-if="collapsed" /><CollapseLeft v-else />
      </button>
    </div>
    <nav>
      <p>工作区</p>
      <button class="pp-nav" aria-current="page" title="我的作品" aria-label="我的作品" @click="$emit('home')">
        <Library /><span>我的作品</span><small>{{ count }}</small>
      </button>
      <router-link class="pp-nav" to="/play" title="入戏" aria-label="入戏"><DramaMask /><span>入戏</span></router-link>
      <GlobalLLMEntryButton />
      <p>创作资源</p>
      <PromptPlazaEntryButton />
      <OnlineSquareEntryButton />
    </nav>
    <div class="rail-bottom">
      <section class="overview">
        <h2><Plot :size="16" />创作统计</h2>
        <dl>
          <div><dt>作品</dt><dd>{{ count }}</dd></div>
          <div><dt>章节</dt><dd>{{ chapters.toLocaleString() }}</dd></div>
          <div><dt>总字数</dt><dd :title="words.toLocaleString()">{{ compactWords.format(words) }}</dd></div>
        </dl>
      </section>
      <a class="pp-nav" href="/architecture.html" target="_blank" rel="noopener" title="架构文档" aria-label="架构文档">
        <BookOpen /><span>架构文档</span><ExternalLink class="external" />
      </a>
      <button class="pp-nav" aria-label="应用设置" title="应用设置" @click="settings.open()"><Settings /><span>应用设置</span></button>
    </div>
  </aside>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { DramaMask, Library, Settings, BookOpen, Plot, ExternalLink, CollapseLeft, ExpandLeft } from '@/components/icons'
import BrandMark from '@/components/brand/BrandMark.vue'
import GlobalLLMEntryButton from '@/components/global/GlobalLLMEntryButton.vue'
import PromptPlazaEntryButton from '@/components/global/PromptPlazaEntryButton.vue'
import OnlineSquareEntryButton from '@/components/global/OnlineSquareEntryButton.vue'
import { useAppSettingsShellStore } from '@/stores/appSettingsShellStore'
import { storageKeys } from '@/config/storageKeys'
import { readStorageBoolean, writeStorageBoolean } from '@/utils/storage'

defineProps<{ count: number; chapters: number; words: number }>()
defineEmits<{ home: [] }>()
const compactWords = new Intl.NumberFormat('zh-CN', { notation: 'compact', maximumFractionDigits: 1 })
const settings = useAppSettingsShellStore()
const collapsed = ref(readStorageBoolean(storageKeys.statsSidebarCollapsed))
function toggle() {
  collapsed.value = !collapsed.value
  writeStorageBoolean(storageKeys.statsSidebarCollapsed, collapsed.value)
}
</script>

<style scoped>
.library-rail {
  width: var(--pp-panel); flex: none; padding: 22px 14px 16px;
  display: flex; flex-direction: column; overflow: auto;
  background: var(--app-surface); border-right: 1px solid var(--app-border);
}
.identity { display: flex; gap: 9px; align-items: center; margin: 0 4px 12px }
.identity strong { font-size: var(--font-size-heading) }
.identity small { display: block; font-size: var(--font-size-caption); letter-spacing: var(--tracking-wide); color: var(--app-text-muted); margin-top: 4px; font-weight: var(--font-weight-medium) }
.toggle, .external, .pp-nav small { margin-left: auto; color: var(--app-text-muted) }
.pp-nav small { color: var(--color-brand); font-size: var(--font-size-label) }
nav p { font-size: var(--font-size-caption); color: var(--app-text-muted); padding: 26px 13px 10px; letter-spacing: var(--tracking-wide) }
nav, .rail-bottom { display: grid; gap: 4px }
.rail-bottom { margin-top: auto; padding-top: 24px }
.pp-nav .external { font-size: var(--font-size-body) }
.overview { margin: 0 5px 12px; padding: 18px 4px; border-block: 1px solid var(--app-divider) }
.overview h2 { font-size: var(--font-size-label); font-weight: var(--font-weight-medium); display: flex; align-items: center; gap: 7px; color: var(--app-text-muted) }
dl { display: flex; margin-top: 12px; justify-content: space-between; gap: 5px }
dl div { display: flex; flex-direction: column-reverse; min-width: 0 }
dt { font-size: var(--font-size-caption); color: var(--app-text-muted) }
dd { font-size: var(--font-size-section); font-weight: var(--font-weight-strong); overflow-wrap: anywhere }
.compact { width: 68px; padding-inline: 10px }
.compact .identity { flex-direction: column }
.compact :is(.identity strong, nav p, .overview, .external), .compact :deep(.pp-nav span), .compact :deep(.pp-nav small) { display: none }
.compact :deep(.pp-nav) { justify-content: center }
@media (max-width: 760px) {
  .library-rail { width: 60px; padding: 16px 8px }
  .identity { margin: 0 auto 16px }
  .identity strong, .toggle, nav p, .overview, .external, :deep(.pp-nav span), :deep(.pp-nav small) { display: none }
  .library-rail :deep(.pp-nav) { justify-content: center }
}
</style>

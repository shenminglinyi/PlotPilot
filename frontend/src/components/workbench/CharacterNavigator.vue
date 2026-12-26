<template>
  <div class="cn" :class="`cn--${layout}`">
    <div class="cn-header">
      <span class="cn-header-title">角色导航</span>
      <span v-if="characters.length > 0" class="cn-header-count">{{ characters.length }}</span>
    </div>

    <n-spin :show="loading" class="cn-spin" size="small">
      <div v-if="characters.length > 0" class="cn-list">
        <div
          v-for="char in characters"
          :key="char.id"
          class="cn-item"
          :class="{ 'cn-item--active': selectedCharacterId === char.id }"
          @click="selectCharacter(char.id)"
        >
          <div class="cn-avatar" :style="{ background: getRoleColor(char.role ?? '') }">
            {{ (char.name ?? '').slice(0, 1) || '?' }}
          </div>
          <div class="cn-info">
            <div class="cn-name-row">
              <span class="cn-name">{{ char.name }}</span>
              <span
                v-if="getStateDotClass(char.mental_state ?? '')"
                class="cn-dot"
                :class="getStateDotClass(char.mental_state ?? '')"
              />
            </div>
            <span class="cn-role-tag" :class="`cn-role-tag--${getRoleCssKey(char.role ?? '')}`">
              {{ getRoleLabel(char.role ?? '') }}
            </span>
          </div>
        </div>
      </div>

      <n-empty
        v-else-if="!loading"
        description="暂无角色"
        size="small"
        style="margin-top: 24px; padding: 0 12px"
      >
        <template #extra>
          <n-button size="small" @click="goToWorldbuilding">
            前往世界观
          </n-button>
        </template>
      </n-empty>
    </n-spin>
  </div>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { useMessage } from 'naive-ui'
import { bibleApi, type CharacterDTO } from '@/api/bible'
import { useWorkbenchDeskTickReload } from '@/composables/useWorkbenchNarrativeSync'
import { WORKBENCH_OPEN_SETTINGS_PANEL_EVENT } from '@/workbench/deskEvents'
import {
  classifyCharacterMentalState,
  getCharacterRoleColor,
  getCharacterRoleCssKey,
  getCharacterRoleLabel,
} from '@/domain/character'

interface Props {
  slug: string
  selectedCharacterId: string | null
  layout?: 'column' | 'rail'
}

const props = withDefaults(defineProps<Props>(), {
  layout: 'column',
})
const emit  = defineEmits<{ 'select-character': [characterId: string | null] }>()

const message    = useMessage()
const loading    = ref(false)
const characters = ref<CharacterDTO[]>([])

function getRoleColor(role: string): string {
  return getCharacterRoleColor(role, 'var(--app-border)')
}

const getRoleCssKey = getCharacterRoleCssKey

const getRoleLabel = getCharacterRoleLabel

// ── Mental state dot ──────────────────────────────────────────────
function getStateDotClass(mental: string): string {
  const severity = classifyCharacterMentalState(mental)
  if (severity === 'normal') return ''
  if (severity === 'danger') return 'cn-dot--danger'
  return 'cn-dot--warning'
}

// ── Selection ─────────────────────────────────────────────────────
function selectCharacter(id: string | null) {
  emit('select-character', id)
}

function goToWorldbuilding() {
  window.dispatchEvent(
    new CustomEvent(WORKBENCH_OPEN_SETTINGS_PANEL_EVENT, { detail: { panel: 'worldbuilding' } }),
  )
}

// ── Data loading ──────────────────────────────────────────────────
async function loadCharacters() {
  if (!props.slug) return
  loading.value = true
  try {
    const bible = await bibleApi.getBible(props.slug)
    characters.value = bible.characters ?? []
  } catch (err: unknown) {
    message.error(err instanceof Error ? err.message : '加载角色失败')
    characters.value = []
  } finally {
    loading.value = false
  }
}

watch(() => props.slug, () => void loadCharacters(), { immediate: true })
useWorkbenchDeskTickReload(() => void loadCharacters())

defineExpose({ loadCharacters })
</script>

<style scoped>
.cn {
  height: 100%;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  background: var(--app-surface);
  border-right: 1px solid var(--plotpilot-split-border);
}

.cn--rail {
  flex-shrink: 0;
  height: auto;
  max-height: 104px;
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: stretch;
  border-right: 0;
  border-bottom: 1px solid var(--plotpilot-split-border);
}

.cn--rail .cn-header {
  border-bottom: 0;
  border-right: 1px solid var(--plotpilot-split-border);
  padding: 8px 12px;
}

.cn--rail .cn-spin,
.cn--rail .cn-spin :deep(.n-spin-container),
.cn--rail .cn-spin :deep(.n-spin-content) {
  min-width: 0;
  height: 100%;
}

.cn--rail .cn-list {
  overflow-x: auto;
  overflow-y: hidden;
  flex-direction: row;
  align-items: center;
  padding: 7px 8px;
}

.cn--rail .cn-item {
  flex: 0 0 auto;
  min-width: 124px;
  max-width: 180px;
  padding: 7px 9px;
}

.cn--rail .cn-item--active {
  border-left-width: 1px;
  border-bottom: 3px solid var(--color-brand, #2563eb) !important;
  padding-left: 9px;
  padding-bottom: 5px;
}

.cn--rail .cn-avatar {
  width: 28px;
  height: 28px;
}

/* ── Header ──────────────────────────────────────────────────────── */

.cn-header {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 11px 14px;
  border-bottom: 1px solid var(--plotpilot-split-border);
}

.cn-header-title {
  font-size: var(--font-size-label);
  font-weight: var(--font-weight-strong);
  color: var(--app-text-primary);
}

.cn-header-count {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 18px;
  height: 16px;
  padding: 0 5px;
  border-radius: 8px;
  font-size: var(--font-size-caption);
  font-weight: var(--font-weight-strong);
  background: var(--app-border);
  color: var(--app-text-muted);
  line-height: var(--line-height-single);
}

/* ── Spin ────────────────────────────────────────────────────────── */

.cn-spin {
  flex: 1;
  min-height: 0;
  overflow: hidden;
}

.cn-spin :deep(.n-spin-content) {
  height: 100%;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

/* ── List ────────────────────────────────────────────────────────── */

.cn-list {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 8px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  scrollbar-width: thin;
  scrollbar-color: var(--app-border) transparent;
}

.cn-list::-webkit-scrollbar       { width: 4px; }
.cn-list::-webkit-scrollbar-track { background: transparent; }
.cn-list::-webkit-scrollbar-thumb { background: var(--app-border); border-radius: 2px; }

/* ── Item ────────────────────────────────────────────────────────── */

.cn-item {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 9px 10px;
  border-radius: 8px;
  border: 1px solid var(--app-border);
  background: var(--app-surface);
  cursor: pointer;
  transition: border-color 0.15s, background 0.15s, box-shadow 0.15s;
}

.cn-item:hover {
  border-color: var(--color-brand-border, rgba(37,99,235,0.3));
  background: var(--color-brand-light, rgba(37,99,235,0.03));
  box-shadow: 0 1px 4px rgba(0,0,0,0.05);
}

.cn-item--active {
  border-color: var(--color-brand, #2563eb) !important;
  border-left-width: 3px;
  background: var(--color-brand-light, rgba(37,99,235,0.05)) !important;
  padding-left: 8px; /* compensate for thicker left border */
}

/* ── Avatar ──────────────────────────────────────────────────────── */

.cn-avatar {
  flex-shrink: 0;
  width: 30px;
  height: 30px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: var(--font-size-label);
  font-weight: var(--font-weight-strong);
  color: #fff;
  line-height: var(--line-height-single);
  user-select: none;
  text-shadow: 0 1px 2px rgba(0,0,0,0.2);
  letter-spacing: normal;
}

/* ── Info ────────────────────────────────────────────────────────── */

.cn-info {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.cn-name-row {
  display: flex;
  align-items: center;
  gap: 5px;
}

.cn-name {
  font-size: var(--font-size-label);
  font-weight: var(--font-weight-medium);
  color: var(--app-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  line-height: var(--line-height-tight);
}

/* ── Mental state dot ────────────────────────────────────────────── */

.cn-dot {
  flex-shrink: 0;
  width: 6px;
  height: 6px;
  border-radius: 50%;
}

.cn-dot--danger  { background: var(--color-danger,  #ef4444); }
.cn-dot--warning { background: var(--color-warning, #f59e0b); }

/* ── Role tag ────────────────────────────────────────────────────── */

.cn-role-tag {
  display: inline-flex;
  align-items: center;
  padding: 1px 6px;
  border-radius: 4px;
  font-size: var(--font-size-caption);
  font-weight: var(--font-weight-strong);
  white-space: nowrap;
  letter-spacing: var(--tracking-label);
  align-self: flex-start;
}

.cn-role-tag--protagonist {
  background: var(--color-brand-light, rgba(37,99,235,0.09));
  color: var(--color-brand, #2563eb);
}

.cn-role-tag--supporting {
  background: var(--color-warning-dim, rgba(245,158,11,0.09));
  color: var(--color-warning, #f59e0b);
}

.cn-role-tag--minor {
  background: var(--app-border);
  color: var(--app-text-muted);
}
</style>

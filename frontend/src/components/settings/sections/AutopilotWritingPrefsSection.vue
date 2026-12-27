<template>
  <div class="writing-prefs">
    <template v-if="!novelSlug">
      <div class="empty-state">
        <div class="empty-title">未绑定书目</div>
        <p class="empty-desc">
          这些参数保存在当前作品的 <span class="mono">generation_prefs</span> 中。请从书库打开作品并进入工作台（路由含
          <span class="mono">/book/&lt;id&gt;/…</span>）后再配置。
        </p>
      </div>
    </template>

    <template v-else>
      <header class="prefs-header">
        <div class="prefs-header-text">
          <h2 class="prefs-title">全托管控制</h2>
          <p class="prefs-sub">
            章末审阅闸门与指挥器相位阈值；开关即时保存，相位阈值需点击保存。
          </p>
        </div>
        <n-tag v-if="novelTitle" size="small" :bordered="false" class="book-tag">{{ novelTitle }}</n-tag>
      </header>

      <n-spin :show="loading">
        <div class="prefs-stack">
          <!-- 章末审阅闸门（paused_for_review） -->
          <n-card size="small" :bordered="true" class="prefs-card">
            <div class="card-head">
              <span class="card-title">章末审阅闸门</span>
              <n-text depth="3" class="card-caption">
                与小说家「一章一停 / 硬伤打回」对齐。开启后全托管在每章审计结束进入<n-text strong>待审阅</n-text>，须在工作台点「恢复」才继续；全自动模式会跳过常规审阅，单独开启的严重文风告警仍会暂停。
              </n-text>
            </div>
            <n-divider class="card-divider" />

            <div class="row">
              <div class="row-label">
                <span class="row-title">每章通过后暂停</span>
                <n-text depth="3" class="row-hint">
                  无条件每章停顿，便于人工手改再审下一章。
                </n-text>
              </div>
              <n-switch
                :value="pauseAfterEachAudit"
                :loading="patching === 'pause_after_each_chapter_audit'"
                size="large"
                @update:value="(v: boolean) => onAuditGatePref('pause_after_each_chapter_audit', v)"
              >
                <template #checked>已启用</template>
                <template #unchecked>已关闭</template>
              </n-switch>
            </div>

            <n-divider class="inner-divider" />

            <div class="row">
              <div class="row-label">
                <span class="row-title">硬伤时暂停</span>
                <n-text depth="3" class="row-hint">
                  章后叙事同步失败（<span class="mono">narrative_sync_ok=false</span>），或文风在有限次改写后仍低于阈值告警时，停机待人而非直接开写下一章。
                </n-text>
              </div>
              <n-switch
                :value="auditPauseOnHardFail"
                :loading="patching === 'audit_pause_on_hard_fail'"
                size="large"
                @update:value="(v: boolean) => onAuditGatePref('audit_pause_on_hard_fail', v)"
              >
                <template #checked>已启用</template>
                <template #unchecked>已关闭</template>
              </n-switch>
            </div>

            <n-divider class="inner-divider" />

            <div class="row">
              <div class="row-label">
                <span class="row-title">文风检测达到阈值时暂停</span>
                <n-text depth="3" class="row-hint">
                  默认在判定为「严重」时暂停。全自动托管也会等待你确认。
                </n-text>
              </div>
              <n-switch
                :value="auditPauseOnAntiAiSevere"
                :loading="patching === 'audit_pause_on_anti_ai_severe'"
                size="large"
                @update:value="(v: boolean) => onAuditGatePref('audit_pause_on_anti_ai_severe', v)"
              >
                <template #checked>已启用</template>
                <template #unchecked>已关闭</template>
              </n-switch>
            </div>
            <template v-if="auditPauseOnAntiAiSevere">
              <n-divider class="inner-divider" />
              <div class="row">
                <div class="row-label">
                  <span class="row-title">自定义暂停分数</span>
                  <n-text depth="3" class="row-hint">达到设定分数即暂停。可填 0.1 至 100，留空使用「严重」判定。</n-text>
                </div>
                <n-input-number v-model:value="styleThreshold" placeholder="默认"
                  :min="0.1" :max="100" :precision="1" clearable :show-button="false" aria-label="自定义暂停分数"
                  style="width: 110px; flex: none" :disabled="!!patching"
                  @update:value="saveStyleThreshold" />
              </div>
              <n-divider class="inner-divider" />
              <div class="row">
                <div class="row-label">
                  <span class="row-title">自动起草局部改写</span>
                  <n-text depth="3" class="row-hint">
                    暂停时选一个命中较多的段落，额外调用一次模型，可能产生费用。草稿显示在托管面板，原文保留。
                  </n-text>
                </div>
                <n-switch :value="suggestStyleRewrite" :disabled="!!patching"
                  :loading="patching === 'audit_suggest_style_rewrite'"
                  @update:value="(v: boolean) => onAuditGatePref('audit_suggest_style_rewrite', v)" />
              </div>
            </template>
          </n-card>

          <!-- 指挥器相位 -->
          <n-card size="small" :bordered="true" class="prefs-card prefs-card-advanced">
            <div class="card-head">
              <span class="card-title">指挥器相位</span>
              <n-text depth="3" class="card-caption">
                按本章已消耗字数占预算的比例切换铺陈 / 收束 / 着陆提示。留空则使用内置
                {{ (DEFAULT_CONVERGE * 100).toFixed(0) }}% / {{ (DEFAULT_LAND * 100).toFixed(0) }}%。
              </n-text>
            </div>
            <n-divider class="card-divider" />

            <n-grid cols="1 520:2" :x-gap="20" :y-gap="16">
              <n-gi>
                <div class="field-block">
                  <span class="field-label">铺陈 → 收束</span>
                  <n-text depth="3" class="field-sublabel">消耗占比 &lt; 该值时保持铺陈</n-text>
                  <n-input-number
                    v-model:value="convergeInput"
                    class="field-input"
                    :min="0.01"
                    :max="0.99"
                    :step="0.01"
                    :precision="2"
                    clearable
                    placeholder="例如 0.75"
                  />
                </div>
              </n-gi>
              <n-gi>
                <div class="field-block">
                  <span class="field-label">收束 → 着陆</span>
                  <n-text depth="3" class="field-sublabel">达到该占比后进入着陆提示</n-text>
                  <n-input-number
                    v-model:value="landInput"
                    class="field-input"
                    :min="0.02"
                    :max="1"
                    :step="0.01"
                    :precision="2"
                    clearable
                    placeholder="例如 0.92"
                  />
                </div>
              </n-gi>
            </n-grid>

            <n-text v-if="conductorError" type="warning" class="conductor-error">
              {{ conductorError }}
            </n-text>

            <div class="actions">
              <n-button quaternary size="small" :loading="savingConductor" @click="resetConductorDefaults">
                恢复内置默认
              </n-button>
              <n-button type="primary" size="small" :loading="savingConductor" @click="saveConductorThresholds">
                保存相位阈值
              </n-button>
            </div>
          </n-card>
        </div>
      </n-spin>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useMessage } from 'naive-ui'
import { novelApi, type GenerationPrefsDTO } from '@/api/novel'
import { WORKBENCH_GENERATION_PREFS_UPDATED_EVENT } from '@/workbench/deskEvents'

const route = useRoute()
const message = useMessage()

const DEFAULT_CONVERGE = 0.75
const DEFAULT_LAND = 0.92

const novelSlug = computed(() => String(route.params.slug ?? '').trim())

const loading = ref(false)
const novelTitle = ref('')
const patching = ref<string | null>(null)
const savingConductor = ref(false)

const pauseAfterEachAudit = ref(false)
const auditPauseOnHardFail = ref(false)
const auditPauseOnAntiAiSevere = ref(false)
const styleThreshold = ref<number | null>(null)
const suggestStyleRewrite = ref(false)

const convergeInput = ref<number | null>(null)
const landInput = ref<number | null>(null)

const conductorError = ref('')

function applyPrefs(p?: GenerationPrefsDTO | null) {
  const p2 = p ?? {}
  pauseAfterEachAudit.value = Boolean(p2.pause_after_each_chapter_audit)
  auditPauseOnHardFail.value = Boolean(p2.audit_pause_on_hard_fail)
  auditPauseOnAntiAiSevere.value = Boolean(p2.audit_pause_on_anti_ai_severe)
  styleThreshold.value = p2.audit_style_threshold ?? null
  suggestStyleRewrite.value = Boolean(p2.audit_suggest_style_rewrite)

  convergeInput.value =
    typeof p2.conductor_converge_threshold === 'number' && Number.isFinite(p2.conductor_converge_threshold)
      ? p2.conductor_converge_threshold
      : null
  landInput.value =
    typeof p2.conductor_land_threshold === 'number' && Number.isFinite(p2.conductor_land_threshold)
      ? p2.conductor_land_threshold
      : null
  conductorError.value = ''
}

function validateConductorInputs(): boolean {
  const cv = convergeInput.value
  const lv = landInput.value
  if (cv != null && !(cv > 0 && cv < 1)) {
    conductorError.value = '「铺陈 → 收束」须在 0 与 1 之间（不含端点）。'
    return false
  }
  if (lv != null && !(lv > 0 && lv <= 1)) {
    conductorError.value = '「收束 → 着陆」须在 0 与 1 之间（可等于 1）。'
    return false
  }
  if (cv != null && lv != null && cv >= lv) {
    conductorError.value = '「铺陈 → 收束」须小于「收束 → 着陆」。'
    return false
  }
  const effLand = lv ?? DEFAULT_LAND
  const effConv = cv ?? DEFAULT_CONVERGE
  if (cv != null && cv >= effLand) {
    conductorError.value = `「铺陈 → 收束」须小于实际着陆阈值（当前另一项为空，内置着陆为 ${effLand}）。`
    return false
  }
  if (lv != null && effConv >= lv) {
    conductorError.value = `「收束 → 着陆」须大于实际铺陈阈值（当前另一项为空，内置铺陈切换点为 ${effConv}）。`
    return false
  }
  conductorError.value = ''
  return true
}

watch([convergeInput, landInput], () => {
  if (conductorError.value) validateConductorInputs()
})

async function loadNovel() {
  const slug = novelSlug.value
  if (!slug) return
  loading.value = true
  try {
    const n = await novelApi.getNovel(slug)
    novelTitle.value = n.title || slug
    applyPrefs(n.generation_prefs)
  } catch (e) {
    message.error(e instanceof Error ? e.message : '加载书目失败')
  } finally {
    loading.value = false
  }
}

async function mergePrefs(patch: Partial<GenerationPrefsDTO>) {
  const slug = novelSlug.value
  if (!slug) return
  const n = await novelApi.updateNovel(slug, { generation_prefs: patch })
  applyPrefs(n.generation_prefs)
  window.dispatchEvent(new CustomEvent(WORKBENCH_GENERATION_PREFS_UPDATED_EVENT))
}

function saveStyleThreshold(value: number | null) {
  return onAuditGatePref('audit_style_threshold', value)
}

async function onAuditGatePref<K extends
  | 'pause_after_each_chapter_audit'
  | 'audit_pause_on_hard_fail'
  | 'audit_pause_on_anti_ai_severe'
  | 'audit_suggest_style_rewrite'
  | 'audit_style_threshold'
>(key: K, value: GenerationPrefsDTO[K]) {
  const slug = novelSlug.value
  if (!slug) return
  patching.value = key
  try {
    await mergePrefs({ [key]: value })
    message.success('已保存')
  } catch (e) {
    message.error(e instanceof Error ? e.message : '保存失败')
    await loadNovel()
  } finally {
    patching.value = null
  }
}

async function saveConductorThresholds() {
  if (!validateConductorInputs()) return
  const slug = novelSlug.value
  if (!slug) return
  savingConductor.value = true
  try {
    await mergePrefs({
      conductor_converge_threshold: convergeInput.value,
      conductor_land_threshold: landInput.value,
    })
    message.success('相位阈值已保存')
  } catch (e) {
    message.error(e instanceof Error ? e.message : '保存失败')
    await loadNovel()
  } finally {
    savingConductor.value = false
  }
}

async function resetConductorDefaults() {
  const slug = novelSlug.value
  if (!slug) return
  savingConductor.value = true
  try {
    await mergePrefs({
      conductor_converge_threshold: null,
      conductor_land_threshold: null,
    })
    convergeInput.value = null
    landInput.value = null
    conductorError.value = ''
    message.success('已恢复内置默认')
  } catch (e) {
    message.error(e instanceof Error ? e.message : '保存失败')
    await loadNovel()
  } finally {
    savingConductor.value = false
  }
}

watch(
  novelSlug,
  (s) => {
    if (s) void loadNovel()
    else {
      novelTitle.value = ''
      applyPrefs(null)
    }
  },
  { immediate: true }
)
</script>

<style scoped>
.writing-prefs {
  max-width: 720px;
}

.prefs-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 20px;
}

.prefs-title {
  margin: 0 0 0.375rem;
  font-size: var(--font-size-title);
  font-weight: var(--font-weight-strong);
  letter-spacing: var(--tracking-label);
  color: var(--app-text-primary, #0f172a);
}

.prefs-sub {
  margin: 0;
  font-size: var(--font-size-label);
  line-height: var(--line-height-ui);
  color: var(--app-text-secondary, #64748b);
  max-width: 520px;
}

.book-tag {
  flex-shrink: 0;
  font-weight: var(--font-weight-medium);
  border-radius: 999px;
  background: var(--app-surface-muted, rgba(148, 163, 184, 0.18)) !important;
}

.prefs-stack {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.prefs-card {
  border-radius: 12px;
  overflow: hidden;
}

.prefs-card :deep(.n-card__content) {
  padding: 18px 20px 20px;
}

.prefs-card-advanced :deep(.n-card__content) {
  padding-bottom: 16px;
}

.card-head {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.card-title {
  font-size: var(--font-size-body);
  font-weight: var(--font-weight-strong);
  color: var(--app-text-primary, #0f172a);
}

.card-caption {
  font-size: var(--font-size-caption);
  line-height: var(--line-height-ui);
  max-width: 640px;
}

.card-divider {
  margin: 14px 0 16px;
}

.inner-divider {
  margin: 18px 0;
}

.row {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
}

.row-valign {
  align-items: center;
}

.row-label {
  flex: 1;
  min-width: 0;
}

.row-title {
  display: block;
  font-size: var(--font-size-body);
  font-weight: var(--font-weight-medium);
  color: var(--app-text-primary, #1e293b);
  margin-bottom: 0.25rem;
}

.row-hint {
  font-size: var(--font-size-label);
  line-height: var(--line-height-ui);
  display: block;
  max-width: 460px;
}

.row-title.solo-title {
  margin-bottom: 0;
  font-size: var(--font-size-body);
  font-weight: var(--font-weight-medium);
  color: var(--app-text-primary, #1e293b);
}

.field-block {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}

.field-label {
  font-size: var(--font-size-label);
  font-weight: var(--font-weight-medium);
  color: var(--app-text-primary, #334155);
}

.field-sublabel {
  font-size: var(--font-size-caption);
  line-height: var(--line-height-title);
  margin-bottom: 0.25rem;
}

.field-input {
  width: 100%;
  max-width: 280px;
}

.conductor-error {
  display: block;
  margin-top: 0.75rem;
  font-size: var(--font-size-caption);
}

.actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 18px;
  padding-top: 4px;
}

.empty-state {
  padding: 28px 8px 8px;
  border-radius: 12px;
  border: 1px dashed var(--app-border-soft, rgba(148, 163, 184, 0.45));
  background: var(--app-surface-subtle, rgba(248, 250, 252, 0.6));
}

.empty-title {
  font-size: var(--font-size-body);
  font-weight: var(--font-weight-strong);
  margin-bottom: 0.5rem;
  color: var(--app-text-primary, #0f172a);
}

.empty-desc {
  margin: 0;
  font-size: var(--font-size-label);
  line-height: var(--line-height-body);
  color: var(--app-text-secondary, #64748b);
}

.mono {
  font-size: var(--font-size-caption);
  font-family: var(--font-mono);
  padding: 0 5px;
  border-radius: 4px;
  background: var(--app-surface-muted, rgba(148, 163, 184, 0.15));
}
</style>

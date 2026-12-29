<template>
  <article class="role-card" :class="{ 'is-custom': !isMainRole && customEndpoint }">
    <header class="role-header">
      <div class="role-title-group">
        <div class="role-title-row">
          <strong>{{ title }}</strong>
          <span v-if="!isMainRole" class="role-badge" :class="{ custom: customEndpoint }">
            {{ customEndpoint ? '独立接口' : '沿用主力接口' }}
          </span>
        </div>
        <p class="role-desc">{{ description }}</p>
      </div>
      <label v-if="!isMainRole" class="custom-toggle">
        <span>使用独立接口</span>
        <n-switch :aria-label="title + '使用独立接口'" size="small" :value="customEndpoint" :disabled="busy"
          @update:value="emit('update:customEndpoint', $event)" />
      </label>
    </header>

    <p v-if="!isMainRole && !customEndpoint && (profile.base_url || profile.api_key || profile.api_id || profile.use_legacy_chat_completions)" class="role-desc" role="status">
      保存后将移除该任务的独立接口设置。保存前可重新打开开关恢复。
    </p>
    <template v-if="isMainRole || !customEndpoint">
      <div class="shared-model-field">
        <span class="field-label">模型 ID</span>
        <div class="model-input-row">
          <ModelSelector
            ref="modelSelectorRef"
            class="model-input"
            :model-value="profile.model"
            :models="models"
            :disabled="busy"
            :loading="fetching"
            :placeholder="modelPlaceholder"
            @update:model-value="profile.model = $event"
          />
          <n-button
            size="small"
            secondary
            :loading="testing"
            :disabled="busy || !canConnect || !profile.model.trim()"
            @click="emit('test')"
          >
            <template #icon><n-icon><PulseOutline /></n-icon></template>
            测试连接
          </n-button>
        </div>
      </div>
      <ThinkingMode :profile="profile" :busy="busy" />
    </template>

    <template v-else>
      <EndpointGrid
        ref="endpointGridRef"
        :model-value="profile"
        :presets="presets"
        :busy="busy"
        :task="true"
        :models="models"
        :can-fetch="canConnect"
        :fetching="fetching"
        @fetch="emit('fetch')"
      />
      <div class="independent-actions">
        <n-button
          size="small"
          secondary
          :loading="testing"
          :disabled="busy || !canConnect || !profile.model.trim()"
          @click="emit('test')"
        >
          <template #icon><n-icon><PulseOutline /></n-icon></template>
          测试连接
        </n-button>
      </div>
    </template>

    <n-alert v-if="feedback" class="role-feedback" :type="feedback.type" :show-icon="false" role="status">
      {{ feedback.text }}
    </n-alert>

    <div class="role-advanced" :inert="busy">
      <InferenceCollapse
        v-model:temperature="profile.temperature"
        v-model:max-tokens="profile.max_tokens"
        v-model:timeout-seconds="profile.timeout_seconds"
      />
      <details>
        <summary>{{ isMainRole ? '档案名称、备注与高级参数' : '备注与高级参数' }}</summary>
        <div class="extra-fields">
          <label v-if="isMainRole">
            档案名称
            <n-input v-model:value="profile.name" />
          </label>
          <label>
            备注
            <n-input v-model:value="profile.notes" type="textarea" :autosize="{ minRows: 1, maxRows: 4 }" />
          </label>
          <label v-for="field in extraFields" :key="field">
            {{ field }} · JSON
            <n-input v-model:value="profile.json[field]" type="textarea" :autosize="{ minRows: 2, maxRows: 8 }" />
          </label>
        </div>
      </details>
    </div>
  </article>
</template>

<script setup lang="ts">
import ThinkingMode from "@/components/workbench/ThinkingMode.vue"
import ModelSelector from "@/components/workbench/ModelSelector.vue"
import { ref } from 'vue'
import { Activity as PulseOutline } from '@/components/icons'
import type { LLMPreset, ModelItem } from '@/api/llmControl'
import EndpointGrid from '../settings/sections/EngineMatrixEndpointGrid.vue'
import InferenceCollapse from '../settings/sections/EngineMatrixInferenceCollapse.vue'
import { extraFields, type ProfileDraft } from './llmProfiles'

export interface RoleFeedback {
  type: 'success' | 'warning' | 'error'
  text: string
}

const profile = defineModel<ProfileDraft>({ required: true })

defineProps<{
  title: string
  description: string
  isMainRole: boolean
  customEndpoint: boolean
  presets: LLMPreset[]
  models: ModelItem[]
  modelPlaceholder: string
  busy: boolean
  canConnect: boolean
  testing: boolean
  fetching: boolean
  feedback?: RoleFeedback
}>()

const emit = defineEmits<{
  'update:customEndpoint': [boolean]
  fetch: []
  test: []
}>()

const modelSelectorRef = ref<InstanceType<typeof ModelSelector> | null>(null)
const endpointGridRef = ref<InstanceType<typeof EndpointGrid> | null>(null)

async function openModelList() {
  if (modelSelectorRef.value) {
    await modelSelectorRef.value.open()
  } else {
    await endpointGridRef.value?.openModelList()
  }
}

defineExpose({ openModelList })
</script>

<style scoped>
.role-card {
  grid-template-columns: minmax(0, 1fr);
  display: grid;
  gap: 10px;
  padding: 12px 14px;
  border-radius: 10px;
  border: 1px solid var(--app-border);
  background: var(--app-surface-subtle);
  min-width: 0;
}
.role-card.is-custom {
  border-color: var(--color-brand-border);
  background: var(--app-surface);
}
.role-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  flex-wrap: wrap;
}
.role-title-group {
  display: grid;
  gap: 2px;
  min-width: 0;
}
.role-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.role-title-row strong {
  font-size: var(--font-size-body);
  font-weight: var(--font-weight-strong);
  color: var(--app-text-primary);
}
.role-badge {
  font-size: var(--font-size-caption);
  line-height: var(--line-height-ui);
  padding: 1px 7px;
  border-radius: 999px;
  background: var(--app-surface);
  border: 1px solid var(--app-border);
  color: var(--app-text-muted);
}
.role-badge.custom {
  background: var(--color-brand-light);
  border-color: var(--color-brand-border);
  color: var(--color-brand);
}
.role-desc {
  margin: 0;
  font-size: var(--font-size-caption);
  line-height: var(--line-height-ui);
  color: var(--app-text-muted);
}
.custom-toggle {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: var(--font-size-caption);
  color: var(--app-text-secondary);
  cursor: pointer;
  user-select: none;
  flex-shrink: 0;
}
.shared-model-field {
  display: grid;
  gap: 5px;
}
.field-label {
  font-size: var(--font-size-label);
  font-weight: var(--font-weight-strong);
  color: var(--app-text-secondary);
}
.model-input-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.model-input {
  flex: 1 1 180px;
  min-width: 0;
}
.independent-actions {
  display: flex;
  justify-content: flex-start;
}
.role-feedback {
  max-height: 96px;
  overflow-y: auto;
  overflow-wrap: anywhere;
}
.role-advanced {
  display: grid;
  gap: 8px;
}
.role-advanced details {
  background: var(--app-surface);
  border-radius: 8px;
  border: 1px solid var(--app-border);
}
.role-advanced summary {
  cursor: pointer;
  padding: 8px 12px;
  font-size: var(--font-size-label);
  color: var(--app-text-secondary);
}
.extra-fields {
  padding: 0 12px 12px;
  display: grid;
  gap: 10px;
}
.extra-fields label {
  font-size: var(--font-size-label);
  display: grid;
  gap: 4px;
}
</style>

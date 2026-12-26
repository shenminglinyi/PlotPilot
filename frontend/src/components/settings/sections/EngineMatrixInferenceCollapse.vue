<template>
  <details class="em-infer">
    <summary class="em-infer-summary">
      生成参数 <span>上限 {{ maxTokens.toLocaleString() }} Token · {{ timeoutSeconds }} 秒</span>
    </summary>
    <div class="em-infer-body">
      <label class="em-infer-field">
        <span>温度</span>
        <n-input-number
          class="em-infer-input"
          :value="temperature"
          :min="0"
          :max="2"
          :step="0.05"
          size="small"
          @update:value="onTemperature"
        />
      </label>
      <label class="em-infer-field">
        <span>输出上限（Token）</span>
        <n-input-number
          class="em-infer-input"
          :value="maxTokens"
          :min="1"
          :step="256"
          size="small"
          @update:value="onMaxTokens"
        />
      </label>
      <label class="em-infer-field">
        <span>超时（秒）</span>
        <n-input-number
          class="em-infer-input"
          :value="timeoutSeconds"
          :min="1"
          :step="10"
          size="small"
          @update:value="onTimeout"
        />
      </label>
    </div>
  </details>
</template>

<script setup lang="ts">
import { DEFAULT_MAX_OUTPUT_TOKENS } from '@/constants/llm'

const props = defineProps<{
  temperature: number
  maxTokens: number
  timeoutSeconds: number
}>()

const emit = defineEmits<{
  'update:temperature': [number]
  'update:maxTokens': [number]
  'update:timeoutSeconds': [number]
}>()

function onTemperature(v: number | null) {
  emit('update:temperature', v ?? 0.7)
}

function onMaxTokens(v: number | null) {
  emit('update:maxTokens', Math.max(1, Math.floor(v ?? DEFAULT_MAX_OUTPUT_TOKENS)))
}

function onTimeout(v: number | null) {
  emit('update:timeoutSeconds', Math.max(1, Math.floor(v ?? props.timeoutSeconds)))
}
</script>

<style scoped>
.em-infer {
  border-radius: 8px;
  border: 1px solid var(--app-border);
  background: var(--app-surface-subtle);
  overflow: hidden;
}

.em-infer-summary {
  padding: 9px 12px;
  font-size: var(--font-size-label);
  color: var(--app-text-secondary);
  cursor: pointer;
  user-select: none;
}

.em-infer-summary span { color: var(--app-text-muted); font-size: var(--font-size-caption); margin-left: 6px }

.em-infer[open] .em-infer-summary {
  border-bottom: 1px solid var(--app-border);
}

.em-infer-body {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  padding: 10px 12px;
}

.em-infer-field {
  display: grid;
  gap: 4px;
}

.em-infer-field span {
  font-size: var(--font-size-caption);
  color: var(--app-text-secondary);
}

.em-infer-input {
  width: 100%;
}

@container llm (max-width: 520px) {
  .em-infer-body {
    grid-template-columns: 1fr;
  }
}
</style>

<template>
  <n-select
    ref="selectRef"
    v-model:show="menuOpen"
    class="model-selector"
    :value="modelValue || null"
    :options="options"
    :placeholder="placeholder"
    :disabled="disabled"
    :loading="loading"
    :consistent-menu-width="false"
    filterable
    tag
    clearable
    @update:value="onUpdate"
  >
    <template #empty>
      <span class="model-empty">暂无已获取的模型，可点击「获取模型列表」或直接输入模型 ID 回车</span>
    </template>
  </n-select>
</template>

<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import type { SelectInst } from 'naive-ui'
import type { ModelItem } from '@/api/llmControl'
import { buildModelSelectOptions } from './llmProfiles'

const props = defineProps<{
  modelValue: string
  models: ModelItem[]
  placeholder: string
  disabled: boolean
  loading?: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [string]
}>()

const selectRef = ref<SelectInst | null>(null)
const menuOpen = ref(false)

const options = computed(() => buildModelSelectOptions(props.models, props.modelValue))

function onUpdate(value: string | null) {
  emit('update:modelValue', value ?? '')
}

async function open() {
  await nextTick()
  if (props.disabled) return
  const root = (selectRef.value as unknown as { $el?: HTMLElement } | null)?.$el
  root?.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'instant' })
  selectRef.value?.focus()
  menuOpen.value = true
}

defineExpose({ open })
</script>

<style scoped>
.model-selector {
  width: 100%;
  min-width: 0;
}
.model-empty {
  display: block;
  padding: 6px 8px;
  font-size: var(--font-size-caption);
  line-height: var(--line-height-ui);
  color: var(--app-text-muted);
}
</style>

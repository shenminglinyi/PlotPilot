<template>
  <label class="thinking-mode">
    <span>深度思考</span>
    <n-select :value="mode" :options="options" :disabled="busy" @update:value="change" />
    <small>仅对支持切换的模型生效。收到思考信号后显示状态。</small>
  </label>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useMessage } from 'naive-ui'
import { parseExtra, type ProfileDraft } from './llmProfiles'

const props = defineProps<{ profile: ProfileDraft; busy: boolean }>()
const message = useMessage()
const options = [
  { label: '关闭（默认）', value: 'off' },
  { label: '开启', value: 'on' },
  { label: '跟随模型', value: 'auto' },
]
const mode = computed(() => {
  try {
    const body = parseExtra(props.profile.json.extra_body, 'extra_body')
    const config = body.generationConfig as Record<string, unknown> | undefined
    if (body.thinking || (body.reasoning as { effort?: string })?.effort || body.reasoning_effort || 'enable_thinking' in body || config?.thinkingConfig)
      return '高级参数已指定'
  } catch { return '请检查高级参数' }
  return props.profile.thinking_mode ?? 'off'
})
function change(value: ProfileDraft['thinking_mode']) {
  try {
    const body = parseExtra(props.profile.json.extra_body, 'extra_body')
    for (const key of ['thinking', 'reasoning_effort', 'enable_thinking']) delete body[key]
    const reasoning = body.reasoning as Record<string, unknown> | undefined
    if (reasoning && typeof reasoning === 'object') {
      delete reasoning.effort
      if (!Object.keys(reasoning).length) delete body.reasoning
    }
    const config = body.generationConfig as Record<string, unknown> | undefined
    if (config && typeof config === 'object') delete config.thinkingConfig
    props.profile.json.extra_body = JSON.stringify(body, null, 2)
    props.profile.thinking_mode = value
  } catch { message.error('请先修正高级参数中的 extra_body') }
}
</script>

<style scoped>
.thinking-mode { display:grid; gap:6px; align-content:start; margin-block:6px; font-size:var(--font-size-label) }
small { color:var(--app-text-muted); font-size:var(--font-size-caption); line-height:var(--line-height-ui) }
</style>

<template>
  <section>
    <p v-if="failed" role="alert">版本加载失败。<button class="pp-button" @click="load">重新加载</button></p>
    <p v-else-if="loading" role="status">正在读取版本…</p>
    <p v-else-if="!versions.length">这份模板还没有可查看的版本。</p>
    <template v-else>
      <label>选择版本
        <select v-model="selected">
          <option v-for="(version, index) in versions" :key="version.id" :value="version.id">
            v{{ version.version_number }} {{ index ? '' : '（当前）' }} · {{ version.change_summary }} · {{ version.created_at.slice(0, 16).replace('T', ' ') }}
          </option>
        </select>
      </label>
      <p v-if="!detail" role="status">正在读取正文…</p>
      <template v-else>
        <div class="history-actions">
          <span>{{ busy ? '对照已保存的正文和当前编辑内容。' : '仅恢复正文，保留已有历史。' }}</span>
          <button v-if="selected !== versions[0].id" class="pp-button" :disabled="busy" @click="$emit('restore', detail)">
            <History />恢复为新版本
          </button>
        </div>
        <article v-for="field in parts" :key="field.key">
          <div class="heading">
            <strong>{{ field.title }}</strong>
            <span>{{ field.diff ? '已标出改动范围' : '内容相同' }}</span>
          </div>
          <div v-if="field.diff" class="compare">
            <div v-for="side in sides" :key="side">
              <span>{{ side === 'previous' ? 'v' + detail.version_number : '编辑器内容' }}</span>
              <pre>{{ field.diff[side].before }}<mark :class="side">{{ field.diff[side].highlight }}</mark>{{ field.diff[side].after }}</pre>
            </div>
          </div>
          <details v-if="!field.diff || field.diff.clipped">
            <summary>{{ field.diff ? '查看完整对照' : '查看正文' }}</summary>
            <div class="compare">
              <pre>{{ field.previous || '（空）' }}</pre>
              <pre v-if="field.diff">{{ field.current || '（空）' }}</pre>
            </div>
          </details>
        </article>
      </template>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, shallowRef, watch } from 'vue'
import { promptPlazaApi, type PromptVersion, type PromptVersionDetail } from '@/api/llmControl'
import { History } from '@/components/icons'
import { compareText } from './promptComparison'

const props = defineProps<{ nodeKey: string; baseId: string; system: string; user: string; busy: boolean }>()
const emit = defineEmits<{ restore: [version: PromptVersionDetail]; outdated: [count: number] }>()
const sides = ['previous', 'current'] as const
const versions = shallowRef<PromptVersion[]>([])
const selected = ref('')
const loading = ref(true)
const failed = ref(false)
const detail = shallowRef<PromptVersionDetail>()
const parts = computed(() => [
  { key: 'system', title: '角色与规则', current: props.system, previous: detail.value?.system_prompt ?? '' },
  { key: 'user', title: '写作任务', current: props.user, previous: detail.value?.user_template ?? '' },
].map(part => ({ ...part, diff: compareText(part.previous, part.current) })))

async function load() {
  loading.value = true
  failed.value = false
  selected.value = ''
  try {
    versions.value = await promptPlazaApi.getNodeVersions(props.nodeKey)
    const [latest, previous] = versions.value
    if (!latest) return
    if (latest.id !== props.baseId) {
      emit('outdated', versions.value.length)
      selected.value = latest.id
    } else selected.value = (previous ?? latest).id
  } catch { failed.value = true }
  finally { loading.value = false }
}
watch(selected, async (id, _, invalidate) => {
  let cancelled = false
  invalidate(() => { cancelled = true })
  detail.value = undefined
  if (!id) return
  try {
    const data = await promptPlazaApi.getVersionDetail(id)
    if (!cancelled) detail.value = data
  } catch { if (!cancelled) failed.value = true }
})
onMounted(load)
</script>
<style scoped>
.history-actions, .heading { display: flex; gap: 10px; align-items: center; flex-wrap: wrap }
.history-actions { justify-content: space-between; margin: 10px 0 }
.compare { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(225px, 100%), 1fr)); gap: 12px; margin-top: 8px }
.compare > * { min-width: 0 }
article { padding: 16px 0; border-top: 1px solid var(--app-border) }
span, summary { color: var(--app-text-secondary); font-size: var(--font-size-label) }
button, summary { color: var(--color-brand) }
summary { cursor: pointer; margin-top: 10px }
mark { color: inherit; background: color-mix(in srgb, var(--color-brand) 19%, transparent); border-bottom: 1px solid var(--color-brand) }
mark.previous { background: color-mix(in srgb, var(--pp-warm) 16%, transparent); border-color: var(--pp-warm) }
mark:empty::before { content: '│' }
</style>

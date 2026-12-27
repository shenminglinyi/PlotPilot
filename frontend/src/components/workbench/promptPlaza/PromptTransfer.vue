<template>
  <n-modal preset="card" title="导入与备份" :show="true" style="width: min(92vw, 640px)" :mask-closable="false"
    :closable="!busy" :close-on-esc="!busy" @update:show="close">
    <div class="transfer">
      <template v-if="!report">
        <div class="backup">
          <div><strong>备份本地模板</strong><p>保存 {{ nodes.length }} 份模板的当前版本，不含历史和试填值。</p></div>
          <button class="pp-button" :disabled="busy" @click="backup"><Download />下载 JSON</button>
        </div>
        <h3>从文件导入</h3>
        <p v-if="dirty">当前有未保存的编辑，请先保存或撤销编辑再导入。</p>
        <template v-else>
          <input type="file" accept=".json,application/json" aria-label="选择模板文件" :disabled="busy" @change="pick" />
          <p v-if="!bundle">支持单份模板和完整备份。确认前可展开查看每一份正文。</p>
        </template>
        <template v-if="bundle">
          <p>新增 {{ bundle.entries.length - bundle.conflicts }} 份 · 已有 {{ bundle.conflicts }} 份</p>
          <div class="items">
            <details v-for="item in bundle.entries" :key="item.key">
              <summary>{{ item.exists ? labels[policy] : '新增' }} · {{ item.name }}</summary>
              <pre>{{ item.text }}</pre>
            </details>
          </div>
          <fieldset v-if="bundle.conflicts" :disabled="busy">
            <legend>遇到相同标识时</legend>
            <label v-for="(label, key) in labels" :key="key"><input v-model="policy" type="radio" :value="key" /> {{ label }}</label>
          </fieldset>
          <p v-if="policy === 'update'">更新会保留原正文的版本记录。更新内置模板会影响后续写作任务，请先确认文件来源。</p>
          <p v-if="policy === 'copy'">为已有模板创建独立副本，原有模板和工作流保持不变。</p>
        </template>
      </template>
      <template v-else>
        <h3>{{ report.message }}</h3>
        <p v-for="err in report.errors" :key="err">{{ err }}</p>
      </template>
      <p v-if="error" role="alert">{{ error }}</p>
    </div>
    <template #footer>
      <div class="actions">
        <button class="pp-button" :disabled="busy" @click="close">{{ report ? '完成' : '取消' }}</button>
        <button v-if="!report" class="pp-button primary" :disabled="busy || !count" @click="submit"><Upload />{{ count ? '确认导入 ' + count + ' 份' : '确认导入' }}</button>
      </div>
    </template>
  </n-modal>
</template>

<script setup lang="ts">
import { computed, ref, shallowRef } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { NModal } from 'naive-ui'
import { Download, Upload } from '@/components/icons'
import { promptPlazaApi as api, type PromptNode } from '@/api/llmControl'
import { readBundle, downloadBundle } from './promptTools'

const props = defineProps<{ nodes: PromptNode[]; dirty: boolean }>()
const emit = defineEmits<{ close: []; changed: [keys: string[]] }>()
const busy = ref(false)
const bundle = shallowRef<ReturnType<typeof readBundle>>()
const report = shallowRef<Awaited<ReturnType<typeof api.importData>>>()
const error = ref('')
const labels = { skip: '跳过', copy: '另存为副本', update: '更新原模板' }
const policy = ref<keyof typeof labels>('skip')
const count = computed(() => bundle.value ? bundle.value.entries.length - (policy.value === 'skip' ? bundle.value.conflicts : 0) : 0)
onBeforeRouteLeave(() => !busy.value)
function close() { if (!busy.value) emit('close') }
async function backup() {
  busy.value = true
  error.value = ''
  try { downloadBundle('提示词库-' + new Date().toISOString().slice(0, 10), await api.exportAll()) }
  catch { error.value = '下载失败，请检查本地服务后重试。' }
  finally { busy.value = false }
}
async function pick(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  busy.value = true
  bundle.value = undefined
  policy.value = 'skip'
  error.value = ''
  try {
    const content = await file.text()
    const local = new Map(props.nodes.map(node => [node.node_key, node.active_version_id]))
    bundle.value = readBundle(content, local)
  } catch (err) { error.value = err instanceof Error ? err.message : '读取文件失败。' }
  finally { busy.value = false; input.value = '' }
}
async function submit() {
  if (!bundle.value || !count.value || busy.value || props.dirty) return
  busy.value = true
  error.value = ''
  try {
    report.value = await api.importData({
      prompts: bundle.value.prompts,
      on_conflict: policy.value,
      expected_versions: policy.value === 'update' ? bundle.value.versions : undefined,
    })
    const { created, updated } = report.value.summary
    if (created || updated || report.value.errors.length) emit('changed', report.value.changed_keys ?? [])
  } catch { error.value = '导入未完成，请核对本地模板后重试。' }
  finally { busy.value = false }
}
</script>
<style scoped>
.backup, .actions { display: flex; gap: 10px; align-items: center; justify-content: space-between; flex-wrap: wrap }
.backup { border-bottom: 1px solid var(--app-border); padding-bottom: 12px }
.backup button { color: var(--color-brand); background: var(--pp-selected) }
.actions { justify-content: flex-end }
p { color: var(--app-text-secondary); margin: 6px 0; font-size: var(--font-size-label) }
.items { max-height: 30dvh; overflow: auto; margin-bottom: 14px; border: 1px solid var(--app-border); border-radius: 9px; padding: 10px }
fieldset { border: none; padding: 0; margin: 0; display: flex; gap: 16px; flex-wrap: wrap }
legend { padding-bottom: 8px; font-weight: var(--font-weight-strong) }
summary { padding: 5px; cursor: pointer }
pre { font: inherit; white-space: pre-wrap; overflow-wrap: anywhere; padding: 8px; background: var(--app-surface-subtle) }
[role=alert] { color: var(--color-danger) }
</style>

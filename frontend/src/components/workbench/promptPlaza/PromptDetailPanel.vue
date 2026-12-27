<template>
  <section v-if="loading || failed" class="notice" role="status">
    {{ failed ? '无法打开这份模板' : '正在读取模板…' }}
    <button v-if="failed" class="pp-button" @click="load">重试</button>
  </section>
  <section v-else class="editor" @keydown="onShortcut">
    <header>
      <div class="meta">
        <span>{{ node ? node.is_builtin ? '内置模板' : '我的创作' : '新建模板' }}</span>
        {{ categories.get(draft.category) || draft.category }} · {{ node?.output_format === 'json' ? 'JSON' : '文本' }}
        <small v-if="node">{{ conflict === 'changed' ? '编辑基于 ' : '' }}v{{ node.version_count }}</small>
        <span v-if="dirty" class="unsaved" role="status">未保存</span>
      </div>
      <h2>{{ draft.name || '未命名模板' }}</h2>
      <p v-if="node?.is_builtin && node.description" :title="node.description">{{ node.description }}</p>
      <div class="tabs">
        <button class="pp-button" :aria-pressed="tab === 'edit'" @click="tab = 'edit'"><Pencil />编辑</button>
        <button class="pp-button" :aria-pressed="tab === 'preview'" @click="tab = 'preview'"><Play />试填预览</button>
        <button v-if="node" class="pp-button" :aria-pressed="tab === 'history'" @click="tab = 'history'"><History />版本历史 {{ historyCount ?? node.version_count }}</button>
      </div>
    </header>
    <div v-if="conflict" class="conflict" role="alert">
      <span>{{ conflict === 'deleted' ? '这份模板已被删除。可以将当前内容另存为副本。' : '其他窗口已更新这份模板。当前内容仍保留在编辑器里。' }}</span>
      <template v-if="conflict === 'changed'">
        <button v-if="tab !== 'history'" class="pp-button" @click="tab = 'history'">查看差异</button>
        <button class="pp-button" :disabled="busy" @click="reloadCurrent">载入最新版</button>
      </template>
    </div>
    <div ref="body" class="body">
      <fieldset v-show="tab === 'edit'" :disabled="busy">
        <template v-if="!node?.is_builtin">
          <div class="top-fields">
            <label>模板名称<input v-model="draft.name" placeholder="例如，人物行动观察" /></label>
            <label v-if="!node">写作环节
              <select v-model="draft.category">
                <option v-for="[key, name] in categories" :key="key" :value="key">{{ name }}</option>
              </select>
            </label>
          </div>
          <label>用途说明<input v-model="draft.description" placeholder="这份模板适合什么时候用？" /></label>
        </template>
        <label>角色与规则 <small>系统提示词 · {{ draft.system.length }} 字符</small>
          <textarea v-model="draft.system" :rows="node?.is_builtin ? 7 : 3" placeholder="希望 AI 以什么身份工作？需要遵守哪些限制？" />
        </label>
        <label>写作任务 <small>用户提示词 · {{ draft.user_template.length }} 字符</small>
          <textarea v-model="draft.user_template" :rows="node?.is_builtin ? 8 : 5" placeholder="用 {chapter_text} 等变量标出每次需要替换的内容。" />
        </label>
        <label v-if="node">本次修改说明<input v-model="summary" placeholder="选填，方便以后查找版本" /></label>
        <details>
          <summary>变量与工作流信息 · {{ fields.length }} 个变量</summary>
          <label v-if="!node" class="custom-key">模板标识
            <input v-model="customKey" placeholder="留空自动生成，例如 my-character-tool" />
          </label>
          <div v-for="field in fields" :key="field.name" class="field">
            <code>{{ field.name }}</code> {{ field.desc }} {{ field.required ? ' · 必填' : '' }}
          </div>
          <p v-if="node">模板标识 {{ node.node_key }}</p>
          <p v-if="node?.tags.length">标签 {{ node.tags.join('、') }}</p>
          <p v-if="bindings.length">关联工作流 {{ bindings.join('、') }}</p>
          <p v-if="node?.contract_model">输出契约 {{ node.contract_model }}</p>
          <p v-if="node?.source">来源 {{ node.source }}</p>
        </details>
      </fieldset>
      <KeepAlive>
        <PromptPreview v-if="tab === 'preview'" :text="text" :fields="fields" />
      </KeepAlive>
      <PromptHistory v-if="tab === 'history' && node" :node-key="node.node_key" :base-id="node.active_version_id"
        :system="draft.system" :user="draft.user_template" :busy="busy || !!conflict"
        @outdated="outdated" @restore="restore" />
    </div>
    <footer>
      <button v-if="node && !node.is_builtin" class="pp-link danger" aria-label="删除模板" title="删除模板" :disabled="busy || !!conflict" @click="remove"><Trash /></button>
      <button v-if="node" class="pp-button compact" aria-label="导出单份" :disabled="busy || !valid" title="导出当前编辑内容，不含试填值和历史版本" @click="download"><Download /><span>导出单份</span></button>
      <button v-else class="pp-button" :disabled="busy" @click="$emit('cancel')">取消</button>
      <button v-if="dirty" class="pp-button compact reset" title="撤销编辑" aria-label="撤销编辑" :disabled="busy" @click="revert"><Refresh /><span>撤销编辑</span></button>
      <div class="spacer" />
      <button v-if="node" class="pp-button" :disabled="busy || !valid" @click="save(true)"><Copy />另存副本</button>
      <button class="pp-button primary" :disabled="!canSave" title="保存（Ctrl / ⌘ + S）"
        aria-keyshortcuts="Control+S Meta+S" @click="save(false)">
        <SaveDraft />{{ node ? '保存新版本' : '创建模板' }}
      </button>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref, shallowRef, watch } from 'vue'
import { isAxiosError } from 'axios'
import { useDialog, useMessage } from 'naive-ui'
import { Copy, Download, History, Pencil, Play, Refresh, SaveDraft, Trash } from '@/components/icons'
import { promptPlazaApi as api, type PromptNode, type PromptNodeDetail, type PromptVersionDetail } from '@/api/llmControl'
import { fieldsIn, portablePrompt, downloadBundle } from './promptTools'
import PromptHistory from './PromptHistory.vue'
import PromptPreview from './PromptPreview.vue'

const props = defineProps<{ nodeKey: string | null; categories: Map<string, string> }>()
const emit = defineEmits<{ saved: [node: PromptNode]; synced: [node: PromptNode]; deleted: [key: string]; cancel: [] }>()
const message = useMessage()
const dialog = useDialog()
const node = shallowRef<PromptNodeDetail>()
const tab = ref<'edit' | 'preview' | 'history'>('edit')
const loading = ref(false)
const failed = ref(false)
const busy = ref(false)
const conflict = ref<'changed' | 'deleted'>()
const historyCount = ref<number>()
const body = ref<HTMLElement>()
const summary = ref('')
const customKey = ref('')
const original = computed(() => ({
  name: node.value?.name ?? '', description: node.value?.description ?? '',
  category: node.value?.category ?? 'generation', system: node.value?.system ?? '',
  user_template: node.value?.user_template ?? '',
}))
const draft = ref({ ...original.value })
const dirty = computed(() => !!customKey.value || !!summary.value || (Object.keys(original.value) as (keyof typeof draft.value)[])
  .some(key => original.value[key] !== draft.value[key]))
const text = computed(() => [draft.value.system, draft.value.user_template].filter(Boolean).join('\n\n'))
const valid = computed(() => !!(draft.value.name.trim() && text.value.trim()))
const canSave = computed(() => !busy.value && !conflict.value && valid.value && dirty.value)
const fields = computed(() => fieldsIn(text.value, node.value?.variables))
const bindings = computed(() => [...new Set([
  ...node.value?.dag_bindings ?? [], ...node.value?.dag_registry_bindings ?? [],
].map(item => item.display_name || item.node_type))])
defineExpose({ dirty, busy })
watch(tab, () => body.value?.scrollTo(0, 0))

function reset() {
  draft.value = { ...original.value }
  summary.value = ''
  customKey.value = ''
  tab.value = 'edit'
}
async function load() {
  if (!props.nodeKey) return
  loading.value = true
  try {
    node.value = await api.getNodeDetail(props.nodeKey)
    emit('synced', node.value)
    reset()
    failed.value = false
  } catch { failed.value = true }
  finally { loading.value = false }
}
onMounted(load)

function onShortcut(event: KeyboardEvent) {
  if (event.isComposing || !(event.ctrlKey || event.metaKey) || event.key.toLowerCase() !== 's') return
  event.preventDefault()
  event.stopPropagation()
  if (canSave.value && !event.repeat) save(false)
}

function outdated(count: number) {
  conflict.value = 'changed'
  historyCount.value = count
}

function reloadCurrent() {
  const key = props.nodeKey
  if (!key) return
  const refresh = () => write(async () => {
    const latest = await api.getNodeDetail(key)
    node.value = latest
    conflict.value = undefined
    historyCount.value = undefined
    reset()
    emit('synced', latest)
    message.success('已载入 v' + latest.version_count)
  })
  if (!dirty.value) return void refresh()
  dialog.warning({
    title: '放弃当前草稿并载入最新版？',
    content: '载入后将替换编辑器中的未保存内容。需要保留时请先另存副本。',
    positiveText: '载入最新版', negativeText: '保留草稿', onPositiveClick: refresh,
  })
}

function payload() {
  return {
    ...draft.value, name: draft.value.name.trim(),
    tags: node.value?.tags ?? [], output_format: node.value?.output_format ?? 'text' as const,
    variables: [...fields.value, ...(node.value?.variables ?? []).filter(field =>
      field.name.startsWith('_') && 'value' in field)],
  }
}
function download() {
  if (node.value) downloadBundle(draft.value.name, portablePrompt(node.value.node_key, payload()))
}

async function write(action: () => Promise<void>, creating = false) {
  if (busy.value) return
  busy.value = true
  try { await action() }
  catch (err) {
    const response = isAxiosError(err) ? err.response : undefined
    if (!creating && (response?.status === 409 || response?.status === 404)) {
      conflict.value = response.status === 409 ? 'changed' : 'deleted'
      return
    }
    const detail = response?.data?.detail
    message.error(typeof detail === 'string' ? detail : '未能保存，请检查本地服务。当前编辑已保留。')
  }
  finally { busy.value = false }
}

function accept(result: PromptNode, system: string, user: string) {
  node.value = { ...node.value, ...result, system, user_template: user }
  historyCount.value = undefined
  reset()
  emit('saved', result)
}
function save(copy: boolean) {
  if (!valid.value || (!copy && !canSave.value)) return
  const submit = () => write(async () => {
    const data = payload()
    if (copy || !node.value) {
      if (copy) data.name += ' · 副本'
      const result = await api.createNode({ ...data, node_key: copy ? undefined : customKey.value.trim() || undefined })
      emit('saved', result.node)
      message.success(copy ? '已另存副本，原模板保持不变' : '已创建模板')
      await nextTick()
    } else {
      const { name, description, system, user_template } = data
      const result = await api.updateNode(node.value.node_key, {
        name, description, system, user_template, change_summary: summary.value,
        expected_version_id: node.value.active_version_id,
      })
      if (!result.node) throw new Error('未能读取新版本')
      accept(result.node, system, user_template)
      message.success('已保存为 v' + result.node.version_count)
    }
  }, copy || !node.value)
  if (!copy && node.value?.is_builtin) {
    dialog.warning({ title: '更新内置模板？', content: '后续使用此模板的写作任务将采用新内容。只想试验时，可先另存副本。',
      positiveText: '保存新版本', negativeText: '取消', onPositiveClick: submit })
  } else void submit()
}
function revert() {
  dialog.warning({ title: '撤销本次编辑？', content: '已保存的版本不会受到影响。', positiveText: '撤销编辑', negativeText: '取消', onPositiveClick: reset })
}
function restore(version: PromptVersionDetail) {
  const current = node.value
  if (!current) return
  dialog.warning({
    title: '恢复 v' + version.version_number + ' 的正文？',
    content: (dirty.value ? '未保存的编辑将丢失。' : '') + '恢复会创建新版本，已保存的历史仍可查看。',
    positiveText: '确认恢复', negativeText: '取消',
    onPositiveClick: () => write(async () => {
      const result = await api.rollbackNode(current.node_key, version.id, current.active_version_id)
      accept(result.node, version.system_prompt, version.user_template)
      message.success('已恢复正文，生成 v' + result.node.version_count)
    }),
  })
}
function remove() {
  const current = node.value
  if (!current || current.is_builtin) return
  dialog.warning({
    title: '删除「' + current.name + '」？', content: '此模板和全部历史版本都将永久删除。',
    positiveText: '永久删除', negativeText: '取消',
    onPositiveClick: () => write(async () => {
      await api.deleteNode(current.id, current.active_version_id)
      emit('deleted', current.node_key)
      message.success('已删除模板')
    }),
  })
}
</script>

<style scoped>
.notice { margin: auto }
.editor { container-type: inline-size; display: flex; flex-direction: column; flex: 1; min-height: 0; --gutter: clamp(20px, 2.4vw, 44px) }
header, .body, footer { padding: 0 var(--gutter) }
header { padding-top: 24px; border-bottom: 1px solid var(--app-border) }
.meta, .tabs, footer, .top-fields { display: flex; gap: 10px; align-items: center; flex-wrap: wrap }
.top-fields { align-items: flex-end }
.meta, small, p { font-size: var(--font-size-label); color: var(--app-text-secondary) }
.meta span { font-size: var(--font-size-caption); color: var(--color-brand); padding: 2px 9px; background: var(--pp-selected); border-radius: 6px }
.conflict { margin: 10px var(--gutter) 0; display: flex; flex-wrap: wrap; align-items: center; gap: 4px; padding: 8px 12px; border-radius: 8px; background: color-mix(in srgb, var(--pp-warm) 9%, var(--app-surface)); color: var(--pp-warm); font-size: var(--font-size-label) }
.conflict span { flex: 1 1 210px }
.conflict button { padding-inline: 7px; color: var(--color-brand) }
.meta .unsaved { color: var(--pp-warm); background: var(--app-surface-subtle) }
h2 { font-size: var(--font-size-heading); line-height: var(--line-height-title); margin: 10px 0 0; overflow-wrap: anywhere }
header p, h2 { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden }
p { margin: 7px 0 0 }
.tabs { margin-top: 14px; gap: 4px }
.tabs button { border-radius: 0; min-height: 42px; border-bottom: 2px solid transparent }
.tabs button[aria-pressed=true] { color: var(--color-brand); border-color: currentColor; font-weight: var(--font-weight-strong) }
.body { min-height: 0; overflow: auto; overscroll-behavior: contain; flex: 1; padding-block: 20px 30px }
fieldset { display: grid; gap: 20px; border: 0; margin: 0; padding: 0; min-width: 0 }
label { font-weight: var(--font-weight-strong); flex: 1; min-width: 0 }
small { font-weight: var(--font-weight-medium); margin-left: 8px; font-size: var(--font-size-caption) }
.body :deep(:is(input, select, textarea, pre)) {
  box-sizing: border-box; display: block; padding: 10px 13px; border-radius: 9px; color: var(--app-text-primary);
  border: 1px solid var(--app-border); background: var(--app-surface-subtle); width: 100%;
  font: inherit; font-weight: var(--font-weight-body); line-height: var(--line-height-body); margin: 7px 0 0;
}
.body :deep(textarea) { resize: vertical; line-height: var(--line-height-reading) }
.body :deep(pre) { white-space: pre-wrap; overflow-wrap: anywhere; padding: 16px; line-height: var(--line-height-reading) }
.body :deep(:is(textarea,input,select):focus) { outline: 2px solid var(--pp-selected); background: var(--app-surface); border-color: var(--color-brand) }
details { color: var(--app-text-secondary); overflow-wrap: anywhere; font-size: var(--font-size-label) }
.custom-key { display: block; margin-top: 12px }
summary { cursor: pointer; font-weight: var(--font-weight-strong) }
.field { margin-top: 9px }
code { color: var(--color-brand) }
footer { border-top: 1px solid var(--app-border); padding-block: 13px; gap: 3px }
.spacer { flex: 1 }
@media(max-width: 1150px) { footer { padding: 10px 12px } footer button { padding-inline: 8px } footer button.reset { padding-inline: 4px } }
@media(max-height: 760px) { fieldset { gap: 12px } .body { padding-block: 12px 20px } header { padding-top: 12px } header p { -webkit-line-clamp: 1 } .tabs { margin-top: 6px } }
@container (max-width: 530px) {
  header { padding: 9px 14px 0 }
  .body { padding: 14px }
  .tabs { gap: 0; margin-top: 5px; justify-content: space-between }
  .tabs .pp-button { min-height: 36px; padding: 0 6px; gap: 5px; font-size: var(--font-size-label) }
  .meta { gap: 6px }
  h2 { font-size: var(--font-size-section); margin-top: 4px }
  header p { display: none }
  .conflict { margin: 6px 12px 0; padding: 6px 10px; gap: 3px }
  footer { padding: 8px; gap: 2px }
  footer .pp-button { gap: 5px; font-size: var(--font-size-label); padding-inline: 8px }
  footer .compact { min-width: 32px; padding-inline: 5px }
  footer .compact span { display: none }
}
@container (max-width: 365px) {
  footer .pp-button:not(.compact) svg, .tabs button svg { display: none }
  .top-fields { display: grid; gap: 12px }
}
</style>

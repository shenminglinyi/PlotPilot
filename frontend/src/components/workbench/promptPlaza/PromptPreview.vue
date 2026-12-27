<template>
  <section>
    <div class="row">
      <strong>试填变量 · {{ filled }} / {{ visibleFields.length }}</strong>
      <button v-if="chapter && Object.keys(chapterFields).length" class="pp-button" @click="fill(chapterFields)">带入第 {{ chapter.number }} 章</button>
      <button v-if="visibleFields.length" class="pp-button" @click="fill(sampleValues(visibleFields))">填入样书</button>
      <button v-if="filled" class="pp-button" @click="values = {}">清空</button>
    </div>
    <p>本机试填，不调用模型。未填项和复杂表达式保留原文，试填值不会写入模板。</p>
    <button v-if="missing.length" class="pp-button missing" @click="focusMissing">
      还有 {{ missing.length }} 个必填项 · 定位到{{ missing[0].desc }}
    </button>
    <div v-if="visibleFields.length" class="fields">
      <label v-for="field in visibleFields" :key="field.name">
        <span>{{ field.desc }}{{ field.required ? ' *' : '' }}</span>
        <textarea ref="inputs" :value="valueOf(field.name)" :rows="longInputs.has(field.name) ? 4 : 2"
          :aria-required="!!field.required" :placeholder="field.name"
          @input="setValue(field.name, ($event.target as HTMLTextAreaElement).value)" />
      </label>
    </div>
    <div class="row">
      <strong>拼合后的提示词</strong>
      <button class="pp-button" :disabled="!preview.trim()" @click="copy"><Copy />复制全文</button>
    </div>
    <pre>{{ preview || '先在编辑页写下提示词。' }}</pre>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useMessage } from 'naive-ui'
import { Copy } from '@/components/icons'
import type { PromptVariable } from '@/api/llmControl'
import { useChapterPreview } from './chapterPreview'
import { fillText, previewFields, sampleValues } from './promptTools'

const props = defineProps<{ fields: PromptVariable[]; text: string }>()
const visibleFields = computed(() => previewFields(props.text, props.fields))
const inputs = ref<HTMLTextAreaElement[]>([])
const longInputs = new Set(['content', 'chapter_text', 'chapter_content', 'text', 'outline', 'context'])
const chapter = useChapterPreview()
const chapterFields = computed(() => {
  const data = chapter?.value
  if (!data) return {}
  const keys = new Set(visibleFields.value.map(field => field.name))
  return Object.fromEntries(Object.entries({
    chapter_title: data.title, chapter_number: String(data.number), novel_title: data.book, 'novel.title': data.book,
    chapter_text: data.content, chapter_content: data.content, content: data.content, text: data.content,
  }).filter(([key, value]) => keys.has(key) && value))
})
const message = useMessage()
const values = ref<Record<string, string>>({})
const preview = computed(() => fillText(props.text, values.value))
function valueOf(key: string): string {
  return Object.hasOwn(values.value, key) ? values.value[key] : ''
}
const filled = computed(() => visibleFields.value.filter(field => valueOf(field.name).trim()).length)
const missing = computed(() => visibleFields.value.filter(field => field.required && !valueOf(field.name).trim()))
function focusMissing() {
  inputs.value.find(input => input.placeholder === missing.value[0]?.name)?.focus()
}
function setValue(name: string, value: string) {
  values.value = { ...values.value, [name]: value }
}
function fill(samples: Record<string, string>) {
  if (!Object.keys(samples).length) {
    message.info('这份模板没有对应的样书数据，请手动试填。')
    return
  }
  const empty = Object.entries(samples).filter(([key]) => !valueOf(key).trim())
  if (!empty.length) message.info('已有内容已保留。如需重新填入，请先清空。')
  values.value = { ...values.value, ...Object.fromEntries(empty) }
}
async function copy() {
  try {
    await navigator.clipboard.writeText(preview.value)
    message.success('已复制提示词')
  } catch { message.info('请选中下方文本手动复制。') }
}
</script>
<style scoped>
.fields { display: flex; flex-wrap: wrap; gap: 14px; margin: 16px 0 24px }
label { flex: 1 1 240px; min-width: 0; overflow-wrap: anywhere; font-size: var(--font-size-label) }
.row { display: flex; align-items: center; flex-wrap: wrap }
strong { margin-right: auto }
p { margin: 6px 0; color: var(--app-text-secondary); font-size: var(--font-size-label) }
.missing { color: var(--pp-warm); padding-inline: 0; white-space: normal; text-align: left; font-size: var(--font-size-label) }
@container (max-width: 530px) {
  .row button { padding: 0 6px; font-size: var(--font-size-label) }
  .fields { margin: 10px 0 18px }
}
</style>

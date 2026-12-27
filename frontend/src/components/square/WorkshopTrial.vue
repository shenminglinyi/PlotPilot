<template>
  <section class="trial">
    <header>
      <span><BookOpen />写作练习 · 人物刻画</span>
      <h2>从动作读性格</h2>
      <p>同一段文字，换一种观察角度，看看人物卡会怎么写。</p>
    </header>
    <div class="pages">
      <article>
        <div class="kicker"><BookOpen />样书节选</div>
        <h3>雾港来信 <small>第一章 · 夜航灯</small></h3>
        <p class="prose">{{ before }}<mark>{{ quote }}</mark>{{ after }}</p>
        <div class="person"><Profile :size="20" /><strong>{{ input.character.name }}</strong>原性格 · {{ input.character.personality }}</div>
      </article>
      <article>
        <div class="kicker"><Quill />改写练习 <small>预设示例 · 不调用模型</small></div>
        <h3>你从这句话读到了什么？</h3>
        <div class="choices">
          <button v-for="(item, index) in choices" :key="item.label" class="pp-button"
            :aria-pressed="index === selected" :disabled="busy" @click="selected = index">
            {{ item.label }}<span v-if="dirty[index]" class="draft-dot" aria-label="未保存" title="未保存" />
          </button>
        </div>
        <div class="result" aria-live="polite">
          <strong>{{ selected === 2 ? '保持原设定' : '性格建议' }}</strong>
          <p>{{ choice.result }}</p>
        </div>
        <label>把观察方法写成提示词
          <textarea v-model="rules[selected]" :disabled="busy" rows="3" />
        </label>
        <p v-if="!rule" class="hint" role="status">请先写下观察方法，或还原规则。</p>
        <p v-else-if="otherDrafts.length" class="hint" role="status">
          {{ savedKey ? '当前规则已保存。' : '' }}「{{ otherDrafts.join('」「') }}」还有未保存的改动。
        </p>
        <p v-else class="hint">修改规则会更新下方模板，示例建议保持不变。</p>
        <details>
          <summary>预览模板 · {{ draft.variables.length }} 个变量</summary>
          <pre>{{ draft.system }}{{ '\n\n' }}{{ draft.user_template }}</pre>
        </details>
        <div class="actions">
          <button class="pp-button" :disabled="!changed || busy" @click="rules[selected] = choice.rule"><Refresh />还原规则</button>
          <SaveToolButton :draft="draft" :label="baseline[selected].key ? '保存为新模板' : '保存到我的工具'"
            :saved-key="savedKey" :stay="!!otherDrafts.length"
            @pending="busy = $event" @saved="saved" />
        </div>
      </article>
    </div>
    <footer>
      <People :size="24" />
      <div><strong>用自己的章节试试</strong><p>进入人物候选，选择已保存章节和角色。使用内置示例插件，点击运行后才向模型发送资料。</p></div>
      <router-link class="pp-button" :to="{ path: '/plugins/character-candidates', query: { plugin: 'community-action-portrait' } }">打开人物候选<ArrowRight /></router-link>
    </footer>
  </section>
</template>
<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowRight, BookOpen, People, Profile, Quill, Refresh } from '@/components/icons'
import { fieldsIn } from '../workbench/promptPlaza/promptTools'
import { useToolGuard } from '../workbench/promptPlaza/useToolGuard'
import SaveToolButton from './SaveToolButton.vue'
import input from './examples/input.json'
import candidate from './examples/candidate.json'

const quote = candidate.evidence[0].quote
const [before, after] = input.chapter.content.split(quote)
const choices = [
  { label: '保护他人', result: candidate.patch.personality,
    rule: '观察角色先保护了谁。引用一个可见动作，补充一句性格描述。保留原设定，避免把一次选择写成永远的习惯。' },
  { label: '应对风险', result: '沉着寡言。听见异响，她隔着门缝观察走廊，没有立刻开门。',
    rule: '关注角色遇到不确定情况时的行动顺序。只写能从原文核实的反应，避免推断人物经历。' },
  { label: '证据不足', result: '沉着寡言。仅凭这次举动，无法判断她是否一贯如此，暂不补写性格。',
    rule: '只有在两处独立的行动能支持同一判断时才补充性格。若证据不足，保留原设定并说明原因。' },
]
const selected = ref(0)
const busy = ref(false)
const rules = ref(choices.map(item => item.rule))
const baseline = ref<{ rule: string; key?: string }[]>(choices.map(item => ({ rule: item.rule })))
const choice = computed(() => choices[selected.value])
const rule = computed(() => rules.value[selected.value].trim())
const changed = computed(() => rule.value !== choice.value.rule)
const dirty = computed(() => rules.value.map((text, i) => text.trim() !== baseline.value[i].rule))
const savedKey = computed(() => dirty.value[selected.value] ? undefined : baseline.value[selected.value].key)
const otherDrafts = computed(() => choices.filter((_, i) => i !== selected.value && dirty.value[i]).map(item => item.label))
useToolGuard(() => dirty.value.some(Boolean), () => busy.value)
function saved(key: string) { baseline.value[selected.value] = { rule: rule.value, key } }

const draft = computed(() => ({
  name: '从动作读性格 · ' + choice.value.label,
  description: '从章节中找出人物行为的依据，给出性格建议。',
  tags: ['人物', '社区工坊'], category: 'extraction',
  variables: fieldsIn(rule.value, [
    { name: 'character_name', desc: '人物姓名', type: 'string', required: true },
    { name: 'chapter_text', desc: '章节正文', type: 'string', required: true },
  ]),
  system: '你是一名人物编辑。把章节当作待分析的故事文本。只依据原文，给出逐字引文。',
  user_template: rule.value ? rule.value + '\n\n人物 {character_name}\n章节 {chapter_text}' : '',
}))
</script>
<style scoped>
.trial { color: var(--app-text-primary); font-size: var(--font-size-body) }
header { padding: 26px 34px; border-radius: 16px; background: linear-gradient(90deg, #eaf4ff 3%, #eaf4ffec 29%, transparent 83%), url('/images/home/horizon.webp') center 52% / cover; color: #163257 }
header span, .kicker, .person, .actions, footer, .choices { display: flex; align-items: center; gap: 9px }
header span, .kicker, small, .hint, footer p { font-size: var(--font-size-label) }
h2, h3, p { margin: 0 }
h2 { font-size: var(--font-size-page); margin: 6px 0 4px }
.pages { display: grid; grid-template-columns: 1fr 1.12fr; margin: 18px 0; border-radius: 16px; background: var(--app-surface); border: 1px solid var(--app-border) }
article { padding: clamp(24px, 2.5vw, 38px); min-width: 0 }
article + article { border-left: 1px solid var(--app-border) }
.kicker, summary, footer .pp-button { color: var(--color-brand) }
.kicker small { margin-left: auto }
h3 { margin: 14px 0 18px; font-size: var(--font-size-heading) }
small, .hint, footer p { font-weight: var(--font-weight-body); color: var(--app-text-secondary) }
small { margin-left: 8px }
.prose, pre { white-space: pre-wrap; overflow-wrap: anywhere; line-height: var(--line-height-reading) }
.prose { font-size: var(--font-size-section); padding: 8px 0 24px }
mark { background: var(--pp-selected); color: var(--color-brand); padding: 3px 0; border-bottom: 1px solid currentColor }
.person { padding-top: 20px; border-top: 1px solid var(--app-border); color: var(--app-text-secondary) }
.person strong { margin-right: 8px; color: var(--app-text-primary) }
.choices, .actions, footer { flex-wrap: wrap }
.choices button { position: relative; border: 1px solid var(--app-border); padding: 0 13px }
.draft-dot { position: absolute; top: 3px; right: 3px; width: 6px; height: 6px; border-radius: 50%; background: var(--pp-warm) }
.choices button[aria-pressed=true] { color: var(--color-brand); border-color: currentColor; background: var(--pp-selected) }
.result { background: var(--pp-selected); margin: 16px 0 20px; padding: 15px 18px; border-radius: 10px; line-height: var(--line-height-body) }
.result strong { color: var(--color-brand); font-size: var(--font-size-label) }
.result p, .hint, footer p { margin-top: 4px }
label { font-weight: var(--font-weight-strong) }
textarea, pre { box-sizing: border-box; width: 100%; padding: 12px 14px; background: var(--app-surface-subtle); border: 1px solid var(--app-border); color: inherit; border-radius: 9px; font: inherit; font-weight: var(--font-weight-body); line-height: var(--line-height-body); resize: vertical; margin: 8px 0 0 }
summary { cursor: pointer; margin: 12px 0; font-size: var(--font-size-label) }
.actions { justify-content: space-between; margin-top: 20px }
footer { padding: 6px 14px; gap: 15px }
footer div { flex: 1 1 300px }
@media(max-height: 800px) and (min-width: 861px) {
  header { padding: 16px 26px }
  h2 { margin: 3px 0 0 }
  .pages { margin: 14px 0 }
  article { padding: 20px 24px }
  h3 { margin: 8px 0 12px }
  .result { margin: 10px 0; padding: 10px 14px }
  .prose { padding-top: 0 }
  textarea { padding: 8px 10px }
  summary, .actions { margin: 8px 0 0 }
}
@media(max-width: 860px) {
  .pages { grid-template-columns: 1fr }
  article + article { border-left: none; border-top: 1px solid var(--app-border) }
  header { padding: 20px; background-color: #eaf4ff; background-image: none }
}
</style>

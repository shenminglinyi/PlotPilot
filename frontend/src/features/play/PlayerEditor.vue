<template>
  <PlayDialog class="play-modal story-phone hero-editor" :title="title" :busy="saving" @close="dismiss">
    <template #title>
      <button v-if="picking" aria-label="返回主角设定" @click="picking = false"><Back /></button>
      <h2 class="grow">{{ title }}</h2>
    </template>
    <PortraitPicker v-if="picking" name="" :initial="draft.portrait" :automatic-id="automaticId" :commit="choosePortrait" />
    <template v-else>
      <form id="play-player-form" class="phone-body play-form hero-form" @submit.prevent="submit">
        <fieldset :disabled="saving">
          <div class="hero-face-row">
            <button type="button" class="hero-face" aria-label="选择主角头像" @click="picking = true">
              <img v-if="picture" :src="picture" alt="" />
              <span v-else-if="draft.portrait">我</span>
              <Profile v-else :size="34" />
              <small>{{ faceId ? '换头像' : draft.portrait === '' ? 'AI 匹配' : '选头像' }}</small>
            </button>
            <div class="grow">
              <button type="button" class="hero-all" @click="picking = true">
                {{ faceLabel }}
                <span>全部 {{ portraits.length }} 张 <ChevronRight /></span>
              </button>
              <div class="hero-faces">
                <button v-if="!editing || automaticId" type="button" :aria-pressed="draft.portrait === ''"
                  :aria-label="automaticId ? '恢复模型选择' : '首轮由 AI 匹配'" @click="draft.portrait = ''">AI</button>
                <button v-for="card in examples" :key="card.id" :aria-label="card.title"
                  :aria-pressed="draft.portrait === card.id" type="button" @click="draft.portrait = card.id">
                  <img :src="card.url" alt="" />
                </button>
                <button aria-label="上传或选择其他头像" type="button" @click="picking = true"><Plus /></button>
              </div>
            </div>
          </div>
          <div class="hero-details">
            <label>称呼<input v-model="draft.name" maxlength="24" placeholder="怎么称呼你" /></label>
            <label>性别<input v-model="draft.gender" maxlength="16" placeholder="选填" /></label>
            <label>年龄<input v-model="draft.age" maxlength="16" placeholder="选填" /></label>
          </div>
          <div>
            <label>身份或职业
              <input v-model="draft.role" required maxlength="36" placeholder="例如，刚辞职的程序员" />
            </label>
            <div class="hero-options" aria-label="身份示例">
              <button v-for="role in roles" :key="role" type="button" :aria-pressed="draft.role === role"
                @click="draft.role = role">{{ role }}</button>
            </div>
          </div>
          <div>
            <label>性格与特长
              <textarea v-model="draft.traits" rows="2" maxlength="160" placeholder="自己写，或点选下方特质组合"></textarea>
            </label>
            <div class="hero-options" aria-label="性格标签">
              <button v-for="tag in traits" :key="tag" type="button" :aria-pressed="hasTag(tag)"
                @click="toggleTag(tag)">{{ tag }}</button>
            </div>
          </div>
          <label>个人经历
            <textarea v-model="draft.background" rows="3" maxlength="400" placeholder="你的来历、经历、秘密或坚持的事。其他角色不会直接读到这段资料。"></textarea>
          </label>
          <small>人设会随故事发给已配置的模型。上传的头像只保存在本浏览器。</small>
        </fieldset>
      </form>
      <div class="phone-bottom hero-save">
        <p v-if="problem" class="play-error" role="alert">{{ problem }}</p>
        <small v-else-if="draft.portrait === undefined">请选择头像{{ editing ? '' : '，也可以点 AI 让它按人设匹配' }}</small>
        <small v-else-if="!draft.role.trim()">请填写主角的身份或职业</small>
        <small v-else-if="!editing && !draft.portrait">开场时，AI 会根据你的人设匹配头像。</small>
        <small v-else-if="editing">修改会用于后续剧情和对话，已发生的剧情保留。</small>
        <button class="begin" form="play-player-form" :disabled="!canSave">
          {{ saving ? '保存中…' : confirmLabel }} <Check />
        </button>
      </div>
    </template>
  </PlayDialog>
</template>
<script setup lang="ts">
import { computed, reactive, ref } from 'vue'
import { Back, Check, ChevronRight, Plus, Profile } from '@/components/icons'
import type { PlayerProfile } from './api'
import PlayDialog from './PlayDialog.vue'
import PortraitPicker from './PortraitPicker.vue'
import { byId, portraits } from './portraitCatalog'
import { storePlayerPortrait, usePortraitImage } from './portraits'
import './phone.css'

const props = defineProps<{
  initial?: Partial<PlayerProfile>
  editing?: boolean
  portraitFirst?: boolean
  automaticId?: string
  confirmLabel: string
  apply: (profile: PlayerProfile) => Promise<string>
}>()
const emit = defineEmits<{ close: [] }>()
// An empty string opts into automatic matching. A new player has made no choice yet.
const draft = reactive({
  name: '', role: '', gender: '', age: '', traits: '', background: '',
  ...props.initial,
  portrait: props.initial?.portrait,
})
const saving = ref(false)
const canSave = computed(() => !saving.value && !!draft.role.trim() && draft.portrait !== undefined)
const picking = ref(!!props.portraitFirst)
const problem = ref('')
const title = computed(() => picking.value ? '选择主角头像' : '主角设定')
const faceId = computed(() => draft.portrait || props.automaticId || '')
const picture = usePortraitImage(() => faceId.value)
const faceLabel = computed(() => {
  if (!faceId.value) return draft.portrait === '' ? '首轮由 AI 匹配' : '主角头像'
  return byId.get(faceId.value)?.title || (picture.value ? '自选图片' : '文字头像')
})
const examples = ['city-5', 'city-2', 'legend-7', 'space-1'].map(id => byId.get(id)!)
const roles = ['程序员', '侦探', '医师', '游侠', '领航员']
const traits = ['沉着', '直率', '幽默', '善于观察', '擅长交涉']
const tags = computed(() => draft.traits.split('、'))
const hasTag = (tag: string) => tags.value.includes(tag)
function toggleTag(tag: string) {
  const next = hasTag(tag) ? tags.value.filter(t => t !== tag) : [...tags.value, tag]
  const text = next.filter(Boolean).join('、')
  if (text.length <= 160) draft.traits = text
}
async function choosePortrait(value: string) {
  draft.portrait = value
  picking.value = false
}
function dismiss() {
  if (picking.value) picking.value = false
  else emit('close')
}
async function submit() {
  if (!canSave.value || draft.portrait === undefined) return
  saving.value = true
  problem.value = ''
  try {
    draft.portrait = await storePlayerPortrait(draft.portrait)
    problem.value = await props.apply({ ...draft, portrait: draft.portrait, role: draft.role.trim(), name: draft.name.trim() })
    if (!problem.value) emit('close')
  } catch {
    problem.value = '保存失败，请检查浏览器存储权限，或改选图库头像。'
  } finally {
    saving.value = false
  }
}
</script>
<style scoped>
.play-view .play-dialog.hero-editor { width: min(470px, 96vw); height: min(794px, 94dvh); border-radius: 24px; border: 1px solid var(--rule); outline: 0 }
.hero-editor :deep(> section > header) { min-height: 60px; padding: 6px 16px 6px 22px; border-bottom: 1px solid var(--rule) }
.hero-editor :deep(h2) { font-size: var(--font-size-title); color: var(--sun) }
.hero-editor .hero-form { margin-top: 0; padding: 18px 21px; display: block }
.hero-form fieldset { min-width: 0; margin: 0; gap: 16px }
.hero-form label { min-width: 0 }
.hero-form :is(textarea, input) { background: #06081545; border-color: var(--rule); line-height: var(--line-height-body) }
.hero-details { display: grid; grid-template-columns: 1.6fr 1fr 1fr; gap: 9px }
.hero-face-row, .hero-options, .hero-faces, .hero-all span { display: flex; align-items: center }
.hero-face-row { gap: 16px; margin-bottom: 3px }
.story-phone .hero-face { width: 92px; height: 92px; position: relative; flex: none; border: 1px solid var(--rim); border-radius: 24px; color: var(--sun); font: var(--type-title); background: #ffffff0a }
.hero-face img, .hero-faces img { width: 100%; height: 100%; object-fit: cover; border-radius: inherit }
.hero-face small { position: absolute; bottom: -5px; color: var(--sun); background: var(--night); padding: 2px 9px; border-radius: 12px; border: 1px solid var(--rule) }
.story-phone .hero-all { width: 100%; justify-content: space-between; text-align: left; margin-bottom: 5px; font: var(--type-section); gap: 3px }
.hero-all span { color: var(--sun); font: var(--type-label) }
.hero-faces { gap: 7px }
.story-phone .hero-faces button { border-radius: 11px; flex: 1; aspect-ratio: 1; max-width: 50px; min-width: 0; min-height: 0; background: #ffffff12; color: var(--sun) }
.hero-faces button[aria-pressed=true] { outline: 2px solid var(--rim); outline-offset: 1px }
.hero-options { gap: 6px; flex-wrap: wrap; margin-top: 7px }
.story-phone .hero-options button { min-height: 28px; font: var(--type-label); padding: 3px 10px; border-radius: 12px; background: #ffffff09; color: var(--muted) }
.story-phone .hero-options button[aria-pressed=true] { background: var(--sun); color: var(--night) }
.hero-save { padding: 12px 20px 17px; display: grid; gap: 9px; text-align: center }
@media (max-width: 480px) {
  .play-view .play-dialog.hero-editor { height: 100dvh; width: 100vw; border-radius: 0 }
  .hero-editor .hero-form { padding-inline: 15px }
  .hero-face-row { gap: 12px }
  .story-phone .hero-face { width: 76px; height: 76px }
  .hero-faces { gap: 5px }
  .story-phone .hero-all { flex-wrap: wrap }
  .hero-save { padding-bottom: max(16px, env(safe-area-inset-bottom)) }
}
</style>

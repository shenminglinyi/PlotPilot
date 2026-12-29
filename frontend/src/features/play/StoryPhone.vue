<template>
  <PlayDialog title="手机" class="play-modal story-phone" :busy="busy" @close="emit('close')">
    <template #title>
      <div class="device-bar">
        <span>{{ clock }}</span>
        <i aria-hidden="true" />
        <svg width="44" height="14" viewBox="0 0 44 14" fill="currentColor" aria-hidden="true">
          <path d="M0 9h3v4H0zm5-3h3v7H5zm5-3h3v10h-3zm5-2h3v12h-3z" />
          <rect x="24" y="3" width="17" height="9" rx="2" fill="none" stroke="currentColor"/>
          <path d="M26 5h12v5H26zm17 1h1v3h-1z" />
        </svg>
      </div>
    </template>
    <div class="phone-head">
      <button v-if="canBack" :disabled="busy" :aria-label="'返回' + previousTitle" @click="back"><Back /></button>
      <div class="grow">
        <h2>{{ title }}</h2>
        <small v-if="screen === 'chat' && selected">{{ selected.relation }} · {{ selected.attitude }}</small>
        <small v-else-if="screen === 'recipient'">{{ offer ? '赠送「' + offer + '」' : '询问道具或线索' }}</small>
        <small v-else-if="screen === 'portrait'">{{ name || run.source.role }} · 动漫图库</small>
        <small v-else-if="screen === 'picker'">与{{ name }}的私聊</small>
        <small v-else-if="!selected">{{ run.source.book }} · {{ subtitle }}</small>
      </div>
      <button v-if="selected && screen === 'chat'" class="phone-file" :disabled="busy" @click="go('profile', selected.name)">
        <Profile /> 档案
      </button>
      <component v-if="!canBack" :is="tabs.find(tab => tab.view === screen)?.icon" />
    </div>

    <PortraitPicker
      v-if="screen === 'portrait'" :name="name" :initial="gallery.chosen.get(name)"
      :automatic-id="gallery.automatic(name)?.id" :commit="saveNpcPortrait"
    />
    <PhoneInventory v-else-if="screen === 'bag' || screen === 'picker' || screen === 'records'" :scene="run.scene" :contact="name" :records="screen === 'records'"
      @action="emit('action', $event)" @gift="prepare($event, '')" @ask="prepare('', $event)" />
    <PhoneRoles v-else-if="screen === 'roles'" :run="run" :journey="journey"
      @edit="editPlayer('profile')" @portrait="editPlayer('portrait')" @profile="go('profile', $event)" @bag="openTab('bag')" />
    <template v-else-if="!selected">
      <label class="phone-search">
        <Search />
        <input v-model="search" aria-label="搜索联系人" placeholder="搜索姓名或身份" />
      </label>
      <div class="phone-body phone-contacts">
        <p v-if="!contacts.length" class="play-empty">
          {{ journey.people.length ? '没有找到这个人。' : '故事中结识的人会自动加入通讯录。' }}
        </p>
        <div v-for="p in contacts" :key="p.name" class="contact-item">
          <button :aria-label="screen === 'recipient' ? '选择' + p.name : '与' + p.name + '私聊'"
            @click="screen === 'recipient' ? deliver(p.name) : go('chat', p.name)">
            <CastPortrait :name="p.name" :here="p.present" />
            <span class="grow">
              <strong>{{ p.name }} <b v-if="unreadByName.has(p.name)" class="phone-count">{{ unreadByName.get(p.name) }}</b></strong>
              <small>{{ latest.get(p.name)?.reply || p.relation }}</small>
            </span>
          </button>
          <button v-if="screen === 'recipient'" class="phone-file" @click="deliver(p.name)">选择</button>
          <button v-else class="phone-file" :aria-label="p.name + '的档案'" @click="go('profile', p.name)">档案</button>
        </div>
      </div>
      <small class="phone-footnote">
        {{ screen === 'recipient' ? '选择联系人后，在私聊里确认发送。' : '私聊不占行动次数，离场后也能联系。' }}
      </small>
    </template>
    <template v-else-if="screen === 'profile'">
      <div :key="selected.name" class="phone-body phone-profile">
        <CharacterSheet
          :run="run"
          :person="selected"
          @portrait="go('portrait', selected.name)"
          @suggest="(name, draft) => emit('suggest', name, draft)"
        />
      </div>
      <div class="phone-bottom profile-buttons">
        <button class="phone-file" @click="go('picker', selected.name)"><GiftIcon /> 送道具</button>
        <button class="begin" @click="go('chat', selected.name)"><PhoneIcon /> 给{{ selected.name }}发消息</button>
      </div>
    </template>
    <template v-else>
      <div ref="log" class="phone-body phone-log" role="log" aria-label="私聊记录">
        <div v-if="!messages.length && !pending" class="chat-intro">
          <CastPortrait :name="selected.name" />
          <strong>{{ selected.name }}</strong>
          <small>你们的私聊从这里开始</small>
          <p v-if="selected.intent">“{{ selected.intent }}”</p>
        </div>
        <template v-for="(pair, i) in messages" :key="i">
          <small v-if="!i || pair.act !== messages[i-1].act || pair.turn !== messages[i-1].turn" class="chat-time">
            {{ moment(pair) }}
          </small>
          <small v-if="pair.incoming" class="chat-origin">{{ pair.name }} 主动联系了你</small>
          <div v-else class="chat-line outgoing">
            <CastPortrait name="" /><p class="chat-bubble mine">{{ pair.text }}</p>
          </div>
          <div class="chat-line">
            <CastPortrait :name="selected.name" /><p class="chat-bubble">{{ pair.reply }}</p>
          </div>
          <button v-if="pair.gift" class="chat-gift" :disabled="busy" @click="go('records', selected.name)">
            <GiftIcon />
            <span class="grow">
              <strong>{{ pair.gift.name }}</strong>
              <small>{{ giftLabel[pair.gift.status] }}</small>
            </span>
            <ArrowRight />
          </button>
          <small v-if="pair.change" :class="['chat-impact', pair.change > 0 ? 'gain' : 'cost']">
            信任 {{ signed(pair.change) }}<template v-if="!pair.gift"> · {{ pair.reason }}</template>
          </small>
          <div v-if="pair.lead" class="chat-lead">
            <small>{{ pair.lead.kind }} · {{ pair.lead.impact }}</small>
            <button
              v-if="journey.leads?.some(lead => lead.id === pair.lead?.id)"
              :disabled="busy"
              @click="emit('follow', pair.lead)"
            >
              {{ run.scene.ending ? '续演跟进' : '跟进主线' }} <ArrowRight />
            </button>
          </div>
        </template>
        <template v-if="pending">
          <div class="chat-line outgoing">
            <CastPortrait name="" /><p class="chat-bubble mine">{{ pending }}</p>
          </div>
          <div class="chat-line">
            <CastPortrait :name="selected.name" />
            <p class="chat-bubble" :class="{ typing: !preview }">{{ preview || '对方正在输入…' }}</p>
          </div>
        </template>
        <p v-if="failure" class="play-error" role="alert">{{ failure }}</p>
      </div>
      <div class="phone-bottom">
        <button v-if="!model" class="begin" @click="emit('settings')">先配置模型 <ArrowRight /></button>
        <template v-else>
          <div v-if="gift && !pending" class="attached-gift">
            <GiftIcon />
            <span class="grow">送给{{ selected.name }} · {{ gift }}<small>对方收下后将移出背包</small></span>
            <button aria-label="取消赠送" @click="gift = ''"><Close /></button>
          </div>
          <div v-else-if="!pending && !draft && !messages.length" class="chat-ideas">
            <button v-for="q in ideas" :key="q" @click="prefill(q)">{{ q }}</button>
          </div>
          <form class="message-input" @submit.prevent="submit">
            <button v-if="!gift" class="attach-item" type="button" :disabled="busy" aria-label="选择道具" @click="go('picker', selected.name)">
              <Box :size="21" />
            </button>
            <textarea
              v-model="draft"
              ref="input"
              :maxlength="gift ? 490 - gift.length : 500"
              rows="1"
              :disabled="busy"
              :aria-label="'发消息给' + selected.name"
              :placeholder="gift ? '附上留言（可选）' : '发一条消息…'"
              @keydown="onKey"
            />
            <button v-if="pending" type="button" aria-label="停止回复" @click="emit('cancel')"><Stop /></button>
            <button v-else-if="gift" class="confirm-gift" type="submit" :disabled="busy">确认赠送</button>
            <button v-else type="submit" aria-label="发送消息" :disabled="busy || !draft.trim()"><ArrowUp /></button>
          </form>
          <small class="phone-footnote">{{ gift ? '每个场景可向同一角色赠送一次' : '私聊会影响关系和剧情 · 不占行动次数' }}</small>
        </template>
      </div>
    </template>
    <nav v-if="!canBack" class="phone-dock" aria-label="手机应用">
      <button v-for="tab in tabs" :key="tab.view" :aria-current="screen === tab.view ? 'page' : undefined"
        @click="openTab(tab.view)">
        <component :is="tab.icon" :size="22" />
        {{ tab.label }}
        <b v-if="tab.view === 'contacts' && unread.length" class="phone-count">{{ unread.length }}</b>
      </button>
    </nav>
    <div class="device-home" aria-hidden="true" />
  </PlayDialog>
  <PlayerEditor
    v-if="editingPlayer"
    :initial="playerDraft"
    :automatic-id="!run.source.player?.portrait ? gallery.automatic('')?.id : undefined"
    editing
    :portrait-first="editingPlayer === 'portrait'"
    confirm-label="保存主角设定"
    :apply="savePlayer"
    @close="editingPlayer = ''"
  />
</template>

<script setup lang="ts">
import { computed, ref, reactive, nextTick, watch } from 'vue'
import { useNow } from '@vueuse/core'
import { ArrowRight, ArrowUp, Back, Profile, Search, Stop, People, Box, Close } from '@/components/icons'
import { signed, type Journey, type Run, type PhoneMessage, type PhoneLead, type PlayerProfile } from './api'
import { usePhoneInbox } from './phoneInbox'
import { moment } from './journey'
import CastPortrait from './CastPortrait.vue'
import PortraitPicker from './PortraitPicker.vue'
import PlayerEditor from './PlayerEditor.vue'
import { usePortraits } from './portraits'
import PhoneIcon from './PhoneIcon.vue'
import PlayDialog from './PlayDialog.vue'
import CharacterSheet from './CharacterSheet.vue'
import PhoneInventory from './PhoneInventory.vue'
import PhoneRoles from './PhoneRoles.vue'
import GiftIcon from './GiftIcon.vue'
import './phone.css'

const tabs = [
  { view: 'contacts', label: '通讯录', icon: People },
  { view: 'bag', label: '道具', icon: Box },
  { view: 'roles', label: '角色', icon: Profile },
] as const
type Tab = typeof tabs[number]['view']
type Screen = Tab | 'portrait' | 'profile' | 'chat' | 'picker' | 'recipient' | 'records'
type Page = { view: Screen; name: string }
const giftLabel = { received: '对方赠送 · 已收入背包', accepted: '对方已收下', declined: '对方婉拒 · 仍在背包' }
const titles = { portrait: '更换头像', contacts: '通讯录', roles: '角色面板', bag: '道具背包', profile: '人物档案', picker: '选择道具', records: '道具记录', recipient: '选择联系人' }
const pageTitle = (page: Page) => page.view === 'chat' ? page.name : titles[page.view]
const props = defineProps<{
  run: Run
  journey: Journey
  model: string
  busy: boolean
  preview: string
  initial?: { name: string; view: 'profile' | 'chat' | 'roles' }
  savePlayer: (profile: PlayerProfile) => Promise<string>
  send: (recipient: string, text: string, id: string, gift?: string) => Promise<string>
}>()
const emit = defineEmits<{ close: []; settings: []; cancel: []; action: [draft: string]; suggest: [name: string, draft: string]; follow: [lead: PhoneLead] }>()
const gallery = usePortraits()
const editingPlayer = ref<'' | 'profile' | 'portrait'>('')
const playerDraft = computed(() => ({
  ...props.run.source.player,
  role: props.run.source.role,
  portrait: props.run.source.player?.portrait || gallery.chosen.get('') || (gallery.automatic('') ? '' : undefined),
}))
function editPlayer(page: 'profile' | 'portrait') {
  editingPlayer.value = page
}
async function saveNpcPortrait(value: string) {
  await gallery.save(name.value, value)
  back()
}
const now = useNow({ interval: 30000 })
const clock = computed(() => now.value.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false }))
const stack = ref<Page[]>([{ view: 'contacts', name: '' }])
if (props.initial?.view === 'roles') openTab('roles')
else if (props.initial) stack.value.push(props.initial)
const current = computed(() => stack.value[stack.value.length - 1])
const screen = computed(() => current.value.view)
const name = computed(() => current.value.name)
const title = computed(() => pageTitle(current.value))
const canBack = computed(() => stack.value.length > 1)
const previousTitle = computed(() => canBack.value ? pageTitle(stack.value[stack.value.length - 2]) : '')
const subtitle = computed(() => {
  if (screen.value === 'roles') return '我的身份与人物关系'
  if (screen.value === 'bag') return (props.journey.inventory?.filter(i => i.held).length ?? 0) + ' 件随身道具'
  return props.journey.people.length + ' 位联系人'
})
const search = ref('')
const selected = computed(() => props.journey.people.find(p => p.name === name.value))
const messages = computed(() => (props.journey.messages ?? []).filter(m => m.name === name.value))
const { unread, markRead } = usePhoneInbox(() => props.journey)
const unreadByName = computed(() => {
  const counts = new Map<string, number>()
  for (const m of unread.value) counts.set(m.name, (counts.get(m.name) ?? 0) + 1)
  return counts
})
watch([name, screen, messages], () => {
  if (screen.value === 'chat' && selected.value) markRead(name.value)
}, { immediate: true })
const latest = computed(() => {
  const index = new Map<string, PhoneMessage>()
  for (const m of props.journey.messages ?? []) {
    index.delete(m.name)
    index.set(m.name, m)
  }
  return index
})
const contacts = computed(() => {
  const people = new Map(props.journey.people.map(p => [p.name, p]))
  const ordered = new Set([...Array.from(latest.value.keys()).reverse(), ...people.keys()])
  const query = search.value.trim().toLowerCase()
  return Array.from(ordered).flatMap(key => {
    const p = people.get(key)
    return p && (p.name + p.relation).toLowerCase().includes(query) ? [p] : []
  })
})
const ideas = ['你在忙什么？', '你有什么打算？', '怎么看我？']
const drafts = reactive(new Map<string, string>())
const draft = computed({
  get: () => drafts.get(name.value) ?? '',
  set: (value: string) => drafts.set(name.value, value),
})
const log = ref<HTMLElement>()
const input = ref<HTMLTextAreaElement>()
const pending = ref('')
const failure = ref('')
const attachments = reactive(new Map<string, string>())
const gift = computed({
  get: () => attachments.get(name.value) ?? '',
  set: (value: string) => attachments.set(name.value, value),
})
watch(() => props.journey.inventory, items => {
  const held = new Set(items?.filter(i => i.held).map(i => i.name))
  for (const [recipient, item] of attachments) {
    if (!held.has(item)) attachments.delete(recipient)
  }
})
const offer = ref('')
const question = ref('')
let retry: { name: string; text: string; gift: string; id: string } | undefined
function openTab(view: Tab) {
  stack.value = [{ view, name: '' }]
}
function back() {
  if (props.busy || !canBack.value) return
  stack.value.pop()
  failure.value = ''
}
function go(view: Screen, contact = '') {
  if (props.busy) return
  const previous = stack.value.findIndex(p => p.view === view && p.name === contact)
  if (previous !== -1) stack.value.splice(previous + 1)
  else stack.value.push({ view, name: contact })
  failure.value = ''
}
function prepare(item: string, text: string) {
  offer.value = item
  question.value = text
  if (name.value) deliver(name.value)
  else {
    search.value = ''
    go('recipient')
  }
}
function deliver(recipient: string) {
  back()
  go('chat', recipient)
  const alreadySent = messages.value.some(m => m.gift && !m.incoming &&
    m.act === (props.run.source.act ?? 1) && m.turn === props.run.scene.turn)
  if (offer.value && alreadySent) {
    failure.value = '本场已向对方送过礼，推进剧情后再送。'
    return
  }
  if (draft.value.length + question.value.length > (offer.value ? 490 - offer.value.length : 500)) {
    failure.value = '请先缩短未发出的草稿，再选择道具。'
    return
  }
  gift.value = offer.value
  if (question.value) draft.value += question.value
  void nextTick(() => input.value?.focus())
}
function prefill(text: string) {
  draft.value = text
  input.value?.focus()
}
function onKey(event: KeyboardEvent) {
  if (gift.value || event.isComposing || event.shiftKey || event.key !== 'Enter') return
  event.preventDefault()
  void submit()
}
async function submit() {
  const text = draft.value.trim()
  const recipient = name.value
  const item = gift.value
  if (pending.value || props.busy || !recipient || (!text && !item)) return
  if (retry?.name !== recipient || retry.text !== text || retry.gift !== item) {
    retry = { name: recipient, text, gift: item, id: crypto.randomUUID?.() ?? Array.from(crypto.getRandomValues(new Uint32Array(4))).join('-') }
  }
  pending.value = item ? "我想把「" + item + "」送给你。" + text : text
  draft.value = ''
  failure.value = ''
  try {
    const error = await props.send(recipient, text, retry.id, item || undefined)
    if (error) {
      drafts.set(recipient, text)
      failure.value = error
    } else {
      attachments.delete(recipient)
      retry = undefined
    }
  } finally {
    pending.value = ''
    await nextTick()
    input.value?.focus()
  }
}
watch([log, messages, pending, () => props.preview], () => {
  if (log.value) log.value.scrollTop = log.value.scrollHeight
}, { flush: 'post' })
</script>

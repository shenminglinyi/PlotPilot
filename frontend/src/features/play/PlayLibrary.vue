<template>
  <div class="play-library">
    <section v-if="busy && !opened" class="prologue" aria-label="序幕">
      <PlayWait phase="opening" :writing="!!preview.text" :delayed="delayed" @cancel="cancel" />
      <p v-if="preview.text" class="scene-prose">{{ preview.text }}</p>
      <p v-else class="seed-echo">{{ text }}</p>
    </section>
    <template v-else>
      <section class="play-invite">
        <h1>这一回，你想成为谁？</h1>
        <form class="play-seed" @submit.prevent="quickStart">
          <button type="button" class="hero-entry" @click="editPlayer(false)">
            <img v-if="playerImage" :src="playerImage" alt="" />
            <span v-else class="hero-placeholder"><Profile v-if="!player" :size="22" /><b v-else>我</b></span>
            <span class="grow">
              <strong>{{ playerLabel || '设定主角' }}</strong>
              <small>{{ player ? player.traits || (player.portrait ? '编辑人设和头像' : '首轮由 AI 匹配头像') : '自己选头像、身份和性格' }}</small>
            </span>
            <ChevronRight />
          </button>
          <textarea
            rows="2"
            maxlength="4000"
            aria-label="故事开场"
            v-model="text"
            placeholder="故事从哪里开始？你想做成什么事？"
            @keydown.ctrl.enter.prevent="quickStart"
            @keydown.meta.enter.prevent="quickStart"
          />
          <div class="play-actions">
            <button type="button" @click="show('chapter')"><BookOpen />从作品入戏</button>
            <button type="button" @click="show('custom')"><Adjust />设定</button>
            <button class="begin" type="submit" :disabled="!!library.model && !text.trim()">
              {{ !library.model ? '配置模型' : recorded ? '另开新局' : '开始入戏' }}<ArrowRight />
            </button>
          </div>
        </form>
        <button
          type="button"
          v-if="recorded"
          class="reopen"
          :disabled="reopening"
          @click="replayOpening(recorded)"
        >
          <History /> 从《{{ recorded.title }}》序幕重玩 <small>保留原有分支</small>
        </button>
        <div class="seed-ideas">
          <button
            v-for="idea in ideas"
            :key="idea.title"
            :aria-pressed="text === idea.text"
            @click="inspire(idea)"
          >
            <component :is="idea.icon" />{{ idea.title }}
          </button>
        </div>
      </section>
      <div v-if="error && !opened" class="play-error" role="alert">{{ error }}</div>
      <div class="play-columns">
        <section>
          <div class="section-heading">
            <h2>继续游玩</h2>
            <button v-if="library.runs.length > 3" @click="expanded = !expanded">
              {{ expanded ? '收起' : '全部存档' }}<ChevronDown />
            </button>
          </div>
          <div v-if="!library.runs.length" class="play-empty">
            <History :size="23" /> 离开时自动保存，随时回来接着玩。
          </div>
          <router-link
            v-for="item in library.runs.slice(0, expanded ? 100 : 3)"
            :key="item.id"
            :to="'/play/' + item.id"
            class="play-row"
          >
            <span class="run-symbol"><component :is="item.ending ? Bookmark : DramaMask" /></span>
            <span class="grow">
              <strong>{{ item.title }}</strong>
              <small>
                {{ item.role }} · {{ item.act > 1 ? '第 ' + item.act + ' 幕 · ' : ''
                }}{{ item.ending || (item.turn ? '第 ' + item.turn + ' 步' : '序幕') }}
              </small>
            </span>
            <time>{{ time(item.updated_at) }}</time>
            <ChevronRight />
          </router-link>
        </section>
        <aside class="lead-cover">
          <div class="section-heading"><h2>精选剧本</h2></div>
          <div class="play-cover">
            <h2>雾港来信</h2>
            <p>第三声雾笛响起时，你会点亮哪盏灯？</p>
            <div class="play-actions">
              <router-link to="/play/harbor"><DramaMask />进入雾港</router-link>
              <button @click="show('sample')">更多玩法<ChevronDown /></button>
            </div>
          </div>
        </aside>
      </div>
    </template>
    <PlayDialog
      v-if="opened"
      :busy="busy"
      @close="opened = false"
      :title="kind === 'sample' ? '雾港来信 · 玩法' : kind === 'custom' ? '开场设定' : '从作品入戏'"
      class="play-modal"
    >
      <template v-if="busy && effectiveMode === 'open'">
        <PlayWait phase="opening" :writing="!!preview.text" :delayed="delayed" @cancel="cancel" />
        <p v-if="preview.text" class="scene-prose">{{ preview.text }}</p>
      </template>
      <form v-else class="play-form" @submit.prevent="start">
        <fieldset :disabled="busy">
          <template v-if="kind === 'sample'">
            <label v-for="m in modes" :key="m.value" class="play-radio">
              <input v-model="mode" type="radio" :value="m.value" />
              <span>
                <b>{{ m.name }}</b>
                <small>{{ m.description }}</small>
              </span>
            </label>
            <label v-if="mode !== 'open'" class="play-check">
              <input type="checkbox" v-model="strict" />
              改灯前必须取得老周核准
            </label>
          </template>
          <template v-else-if="kind === 'chapter'">
            <label>
              选择作品
              <select v-model="bookId" @change="chooseBook()">
                <option v-for="b in library.books" :value="b.id" :key="b.id">{{ b.title }}</option>
              </select>
            </label>
            <template v-if="book?.chapters.length">
              <label>
                章节
                <select v-model="number" @change="loadSource">
                  <option v-for="c in book.chapters" :key="c.number" :value="c.number">
                    第 {{ c.number }} 章　{{ c.title }}
                  </option>
                </select>
              </label>
              <div v-if="loading">正在读取正文…</div>
              <template v-if="chapter">
                <label>
                  从哪一句接下去？
                  <small>点击一句作为起点。只有高亮句及之前的正文进入故事。</small>
                </label>
                <div class="play-anchors">
                  <button
                    v-for="s in sentences"
                    type="button"
                    :key="s.offset"
                    :aria-pressed="s.offset === offset"
                    @click="offset = s.offset"
                  >
                    {{ s.text }}
                  </button>
                </div>
              </template>
            </template>
            <div v-else class="play-tip">
              暂无可选正文。可以先写一段独立开场。
              <button class="pp-button" type="button" @click="show('custom')">
                <Quill />
                写一段开场
              </button>
            </div>
          </template>
          <template v-else>
            <label>
              剧本名称
              <input v-model="title" placeholder="给这场戏起个名字" :maxlength="80" />
            </label>
            <label>
              故事开场
              <textarea
                rows="4"
                v-model="text"
                :maxlength="4000"
                placeholder="谢幕前四分钟，你在后台捡到一只用红线缝过的舞鞋。"
              ></textarea>
            </label>
          </template>
          <template v-if="kind !== 'sample' || mode === 'open'">
            <div class="form-pair">
              <label>
                主角
                <button type="button" class="hero-entry compact" @click="editPlayer(false)">
                  <img v-if="playerImage" :src="playerImage" alt="" />
                  <Profile v-else />
                  <span class="grow">{{ playerLabel || '设定主角' }}</span>
                  <ChevronRight />
                </button>
              </label>
              <label>
                行动上限
                <select v-model="limit">
                  <option v-for="n in turnLimits" :key="n" :value="n">
                    {{ n ? '最多 ' + n + ' 次' : '不限次数' }}
                  </option>
                </select>
              </label>
            </div>
            <label>
              想达成什么
              <input v-model="goal" :maxlength="110" placeholder="可留空，由剧情决定" />
            </label>
          </template>
        </fieldset>
        <small v-if="effectiveMode !== 'offline' && library.model">
          由 {{ library.model }} 演绎。会向已配置的服务发送{{
            effectiveMode === 'guided' ? '本次行动和当前场景' : '入戏点前最多 4,000 字及本局相关剧情'
          }}，不会写入原书。
        </small>
        <button v-else-if="effectiveMode !== 'offline'" class="pp-button" type="button" @click="settings">
          先在 AI 控制台配置模型
          <ArrowRight />
        </button>
        <p class="play-error" role="alert" v-if="error">{{ error }}</p>
        <div class="play-actions end">
          <button type="button" class="pp-button" :disabled="busy" @click="opened = false">取消</button>
          <button class="pp-button primary" :disabled="!ready || busy" type="submit">
            <Spinner v-if="busy" class="pp-spin" />
            <DramaMask v-else />
            {{ busy ? '正在演绎开场…' : '开始入戏' }}
          </button>
        </div>
      </form>
    </PlayDialog>
    <PlayerEditor
      v-if="editingPlayer"
      :initial="player"
      :confirm-label="beginAfterEdit ? '确认并开始入戏' : '确定主角'"
      :apply="applyPlayer"
      @close="editingPlayer = false"
    />
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onBeforeUnmount, ref } from 'vue'
import { computedAsync } from '@vueuse/core'
import { useRoute } from 'vue-router'
import { useNarration } from './usePlayback'
import PlayDialog from './PlayDialog.vue'
import PlayerEditor from './PlayerEditor.vue'
import { usePortraitImage } from './portraits'
import PlayWait from './PlayWait.vue'
import {
  DramaMask,
  BookOpen,
  Adjust,
  Profile,
  ArrowRight,
  History,
  Quill,
  Quote,
  Moon,
  Star,
  World,
  Bookmark,
  ChevronRight,
  ChevronDown,
  Spinner,
} from '@/components/icons'
import { formatApiError } from '@/utils/apiError'
import {
  play,
  turnLimits,
  type Library,
  type PlayerProfile,
  type Mode,
  type Chapter,
  type Run,
  type Setup,
  type Vista,
} from './api'

const props = defineProps<{ library: Library }>()
const emit = defineEmits<{ start: [Run]; settings: []; vista: [Vista] }>()
const route = useRoute()
const modes = [
  {
    value: 'guided',
    name: '剧情模式',
    description: '三次行动，六个结局。AI 理解你的话，按剧本规则决定后果。',
  },
  {
    value: 'open',
    name: '自由演绎',
    description: '说一句想演的故事，随时可以找人说话、改变主意或去别处。',
  },
  { value: 'offline', name: '离线模式', description: '按作者写好的选项推进，无需调用模型。' },
]
const expanded = ref(false)
const { preview, delayed, begin, cancel, clear } = useNarration((frame) => {
  if (frame.vista && !opened.value) emit('vista', frame.vista)
})
const ideas = [
  {
    title: '偏偏是你',
    icon: Quote,
    vista: 'city',
    text: '霸道女总裁爱上我。我是一个刚从大厂裸辞的普通程序员，想开家自己的小店。',
  },
  {
    title: '宫廷暗局',
    icon: Moon,
    vista: 'ink',
    text: '我是刚登基的少年皇帝。朝臣喊我万岁，遇事却都看向我的老师。今天是我第一次独自上朝。',
  },
  {
    title: '月背来电',
    icon: Star,
    vista: 'orbit',
    text: '我是月背维修站最后一个值夜班的维修工。停电前还剩六小时，三年前坠毁的飞船正在申请降落。我要救出幸存者，保住基地。',
  },
  {
    title: '海边面馆',
    icon: Quill,
    vista: 'tide',
    text: '我接下了外婆留在渔港的面馆，今天试营业，三张桌子，一锅汤。我要在渔汛结束前还清欠租，让它变成老街最热闹的小店。',
  },
  {
    title: '午夜列车',
    icon: World,
    vista: 'city',
    text: '我和六个陌生人困在一列永远不会到站的火车上。下一站，广播念出了我的名字。',
  },
] as const
function inspire(idea: (typeof ideas)[number]) {
  text.value = idea.text
  title.value = goal.value = ''
  emit('vista', idea.vista)
}
const opened = ref(false)
const kind = ref<Setup['kind']>('sample')
const mode = ref<Mode>(props.library.model ? 'guided' : 'offline')
const effectiveMode = computed(() => (kind.value === 'sample' ? mode.value : 'open'))
const busy = ref(false)
const loading = ref(false)
const error = ref('')
const strict = ref(false)
const limit = ref(0)
const player = ref<PlayerProfile>()
const playerImage = usePortraitImage(() => player.value?.portrait ?? '')
const playerLabel = computed(() => [player.value?.name, player.value?.role].filter(Boolean).join(' · '))
const editingPlayer = ref(false)
const beginAfterEdit = ref(false)
function editPlayer(andStart: boolean) {
  beginAfterEdit.value = andStart
  editingPlayer.value = true
}
async function applyPlayer(profile: PlayerProfile) {
  player.value = profile
  editingPlayer.value = false
  if (beginAfterEdit.value) void start()
  return ''
}
const title = ref('')
const goal = ref('')
const text = ref('')
const bookId = ref('')
const number = ref(0)
const chapter = ref<Chapter>()
const book = computed(() => props.library.books.find((b) => b.id === bookId.value))
const offset = ref(0)
const sentences = computed(() => {
  const lines = []
  let end = 0
  for (const part of chapter.value?.content.match(/[^。！？!?\n]+[。！？!?]*[”」』’]*|[。！？!?\n]+/gu) ||
    []) {
    end += Array.from(part).length
    if (part.trim()) lines.push({ text: part.trim(), offset: end })
  }
  return lines
})
const ready = computed(
  () =>
    (effectiveMode.value === 'offline' || !!props.library.model) &&
    (kind.value === 'custom'
      ? !!text.value.trim()
      : kind.value === 'sample' || (!!chapter.value && !!offset.value)),
)
const time = (s: string) =>
  new Date(s).toLocaleString('zh-CN', {
    month: 'numeric',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
let seq = 0
async function loadSource() {
  const stamp = ++seq
  chapter.value = undefined
  offset.value = 0
  error.value = ''
  if (!number.value) {
    loading.value = false
    return
  }
  loading.value = true
  try {
    const data = await play.source(bookId.value, number.value)
    if (stamp === seq) {
      chapter.value = data
      offset.value = sentences.value[0]?.offset || 0
    }
  } catch (e) {
    if (stamp === seq) error.value = formatApiError(e, '正文读取失败')
  } finally {
    if (stamp === seq) loading.value = false
  }
}
function chooseBook(preferred?: number) {
  const chapters = book.value?.chapters || []
  number.value = chapters.find((c) => c.number === preferred)?.number || chapters[0]?.number || 0
  void loadSource()
}
function show(type: Setup['kind']) {
  if (busy.value) return
  error.value = ''
  opened.value = true
  if (kind.value !== type) {
    goal.value = ''
  }
  kind.value = type
  if (type === 'chapter') {
    const books = props.library.books
    bookId.value =
      (
        books.find((b) => b.id === route.query.book || b.slug === route.query.book) ||
        books.find((b) => b.chapters.length) ||
        books[0]
      )?.id || ''
    chooseBook(Number(route.query.chapter))
  }
}
let active = true
onBeforeUnmount(() => {
  active = false
})
const reopening = ref(false)
const fingerprint = computedAsync(async () => {
  const input = text.value.trim()
  if (!input || !window.crypto?.subtle) return
  const digest = await window.crypto.subtle.digest('SHA-256', new TextEncoder().encode(input))
  return { input, hash: Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, '0')).join('') }
})
const recorded = computed(() => {
  const key = fingerprint.value
  if (!key || key.input !== text.value.trim() || title.value || player.value || goal.value || limit.value)
    return
  return props.library.runs.find((item) => item.opening === key.hash)
})
async function replayOpening(saved: Library['runs'][number]) {
  if (reopening.value || busy.value) return
  reopening.value = true
  error.value = ''
  try {
    const state = await play.resume(saved.id)
    const atStart = state.scene.turn
      ? await play.update(state, { operation: 'resume', node_id: state.path[0] })
      : state
    if (active) emit('start', atStart)
  } catch (e) {
    error.value = formatApiError(e, '暂时无法打开这个序幕。')
  } finally {
    reopening.value = false
  }
}
function quickStart() {
  if (busy.value || reopening.value) return
  if (!props.library.model) return emit('settings')
  if (kind.value !== 'custom') goal.value = ''
  kind.value = 'custom'
  void start()
}
async function start() {
  if (busy.value || !ready.value) return
  if (effectiveMode.value === 'open' && !player.value) return editPlayer(true)
  busy.value = true
  error.value = ''
  const payload: Setup = { kind: kind.value, mode: effectiveMode.value, limit: limit.value }
  if (effectiveMode.value === 'open')
    Object.assign(payload, { player: player.value, goal: goal.value.trim() })
  if (kind.value === 'chapter')
    Object.assign(payload, {
      novel_id: bookId.value,
      number: number.value,
      offset: offset.value,
      revision: chapter.value?.revision,
    })
  if (kind.value === 'custom') Object.assign(payload, { title: title.value, text: text.value })
  if (kind.value === 'sample') payload.strict = strict.value && mode.value !== 'open'
  try {
    const run = await play.create(payload, effectiveMode.value === 'open' ? begin() : undefined)
    if (active) emit('start', run)
  } catch (e) {
    error.value = formatApiError(e, '这一幕没有生成，请重试')
  } finally {
    clear()
    busy.value = false
  }
}
onMounted(() => {
  if (route.query.book) show('chapter')
})
function settings() {
  opened.value = false
  emit('settings')
}
</script>

<style scoped>
.play-view .hero-entry {
  justify-content: flex-start;
  gap: 13px;
  text-align: left;
  padding: 0 2px 14px;
  width: 100%;
  margin-bottom: 15px;
  border-bottom: 1px solid var(--rule);
  color: var(--sun);
}
.hero-entry .grow { display: grid; gap: 3px }
.hero-entry :is(small,strong,.grow) { overflow: hidden; white-space: nowrap; text-overflow: ellipsis }
.hero-entry img, .hero-placeholder { width: 48px; height: 48px; border-radius: 15px; flex: none }
.hero-placeholder {
  display: grid;
  place-items: center;
  background: #ffffff0c;
  border: 1px dashed var(--rim);
}
.play-view .hero-entry.compact { padding: 4px 10px; border: 1px solid var(--rule); border-radius: 9px; margin: 0; gap: 6px; min-width: 0 }
.compact img { width: 30px; height: 30px; border-radius: 9px }
.compact .grow { display: block }
.form-pair, .form-pair label { min-width: 0 }
</style>

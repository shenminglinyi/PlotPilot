<template>
  <Scenery :image="picture" :still="still">
    <template v-if="choosing && !radio && !finalTurn && !pendingChoice">
      <button v-if="has('ask')" class="fog-spot spot-child" @click="commit('ask')"><i />听孩子说</button>
      <button v-if="has('read')" class="fog-spot spot-letter" @click="commit('read')"><i />拆开来信</button>
      <button class="fog-spot spot-radio" @click="tune()">
        <i />{{ scene.turn === 0 ? '呼叫老周' : '使用电台' }}
      </button>
    </template>
    <template v-if="choosing && finalTurn && !pendingChoice">
      <button
        v-for="c in options"
        :key="c.id"
        class="fog-spot"
        :class="'spot-' + c.id"
        :aria-pressed="selected?.id === c.id"
        @click="tune(c)"
      >
        <i /><Padlock v-if="c.locked" />{{ channel[c.id] }}
      </button>
    </template>
    <div v-if="signalling === 'west'" class="fog-signal" aria-hidden="true"></div>
    <div v-if="signalling === 'east'" class="fog-signal eastern" aria-hidden="true"></div>
  </Scenery>
  <header class="fog-bar">
    <div class="fog-location">
      <svg
        width="32"
        height="38"
        viewBox="0 0 32 38"
        stroke="currentColor"
        fill="none"
        stroke-linejoin="round"
        aria-hidden="true"
      >
        <path
          d="M9 29l3-14h8l3 14m-10-7 7-3M9 15h14v-3H9zm3-3V6h8v6M10 6l6-4 6 4zM2 7l7 2-7 2m28-4-7 2 7 2M1 29q4 4 8 0t8 0 8 0 6 0M5 34q3 3 6 0t6 0 6 0 5 0"
        />
      </svg>
      <div>
        <b>{{ place }}</b
        ><small
          >{{ time }}<span v-if="!scene.ending"> · 第{{ '一二三'[scene.turn] }}声雾笛</span></small
        >
      </div>
    </div>
    <nav>
      <slot name="tools" />
      <button v-if="!scene.ending || finished" aria-label="值班手记" @click="desk = '值班手记'">
        <BookOpen :size="21" />手记
      </button>
      <button aria-label="游戏菜单" @click="desk = '游戏菜单'"><Menu :size="24" /></button>
    </nav>
  </header>

  <button v-if="beat && !pendingChoice" :key="scene.id + '-' + page" class="fog-next" @click="advance">
    <span class="fog-dialogue" aria-live="polite">
      <span class="fog-voice">{{ beat.voice }}</span>
      <span class="fog-speech">{{ beat.text }}</span>
      <span class="fog-forward">{{ lastLine && !scene.ending ? '行动' : '继续' }}<ChevronRight /></span>
    </span>
  </button>
  <section v-else-if="pendingChoice" class="fog-bottom fog-wait" role="status">
    <span class="fog-meter" aria-hidden="true"
      ><i v-for="n in 9" :key="n" :style="{ animationDelay: n * -0.23 + 's' }"
    /></span>
    <p>{{ response[pendingChoice] || '发话键按下，电台里传来沙沙声。' }}</p>
  </section>
  <section v-else-if="finished" class="fog-end">
    <div class="fog-legend">终　幕</div>
    <h1>{{ scene.ending }}</h1>
    <button class="fog-main" @click="desk = '剧情脉络'">回到选择</button>
    <button @click="desk = '夜航记录'">夜航记录</button>
    <button @click="desk = '续演下一幕'">续演下一幕</button>
    <router-link to="/play/harbor">返回标题</router-link>
  </section>
  <section v-else-if="radio" class="fog-console">
    <button class="fog-leave" @click="putDown"><ChevronLeft />放下话筒</button>
    <div class="fog-legend">雾港海事台</div>
    <div class="fog-ruler" aria-hidden="true">
      <i
        :style="{
          left: ((options.findIndex((c) => c.id === selected?.id) + 0.5) * 100) / options.length + '%',
        }"
      />
    </div>
    <div class="fog-channels">
      <button v-for="c in options" :key="c.id" :aria-pressed="c.id === selected?.id" @click="tune(c)">
        {{ channel[c.id] }}
      </button>
    </div>
    <template v-if="selected">
      <div v-if="selected.id === 'sign'" class="fog-paper">
        <strong>港务处 · 值班簿</strong>
        <p>{{ airText.sign }}</p>
        <small>全港都能听见 · 天亮后接受问询</small>
        <button :disabled="!!busy" @click="commit('sign')"><Quill />签下「林遥」并播报</button>
      </div>
      <template v-else>
        <p class="fog-recipient">{{ audience }}</p>
        <p class="fog-quote">{{ airText[selected.id] }}</p>
        <button class="fog-main" :disabled="!!busy" @click="commit(selected.id)">
          {{ selected.id === 'listen' ? '接收信号' : '按下发话键' }}
        </button>
      </template>
    </template>
  </section>
  <section v-else class="fog-bottom">
    <p v-if="finalTurn && selected" aria-live="polite">
      {{ selected.locked ? selected.hint : selected.title }}
    </p>
    <p v-else>
      {{
        finalTurn
          ? '第三声雾笛响了。你要拨动哪个开关？'
          : scene.turn
            ? '雾越来越浓。还来得及做一件事。'
            : '第三声雾笛前，给那条船一个信号。'
      }}
    </p>
    <div class="fog-intents">
      <button @click="page = 0"><History />回看</button>
      <button
        v-if="selected && !selected.locked"
        class="fog-main"
        :disabled="!!busy"
        @click="commit(selected.id)"
      >
        {{ selected.id === 'close' ? '呼叫救援艇' : '点亮' + channel[selected.id] }}
      </button>
      <button v-if="run.mode === 'guided'" @click="desk = '自由行动'"><Quill />自由行动</button>
    </div>
  </section>
  <div v-if="error && !desk" class="fog-error" role="alert">
    {{ error }}<button @click="error = ''"><Close /></button>
  </div>

  <PlayDialog
    v-if="desk"
    :class="{ 'with-map': desk === '剧情脉络' }"
    :key="desk"
    :title="desk"
    :busy="!!busy"
    @close="dismiss"
  >
    <template v-if="desk === '游戏菜单'">
      <button class="fog-row" @click="dismiss">继续值班<ChevronRight /></button>
      <button class="fog-row" @click="desk = '剧情脉络'">剧情图<Branch /></button>
      <button v-if="!scene.ending || finished" class="fog-row" @click="desk = '摘录'">摘录<Quill /></button>
      <button class="fog-row" @click="openSettings">设置<Settings /></button>
      <router-link class="fog-row" to="/play/harbor">返回标题<Back /></router-link>
      <p class="fog-muted">{{ busy || '进度已自动保存' }}</p>
    </template>
    <template v-else-if="desk === '值班手记'">
      <h3>{{ run.source.role }} · {{ run.source.chapter }}</h3>
      <p>{{ run.source.goal }}</p>
      <p v-if="run.source.strict">改灯须经老周核准。</p>
      <h3>人 物</h3>
      <p v-for="p in scene.people" :key="p.name">
        <b>{{ p.name }}</b
        >　{{ p.status }}
      </p>
      <h3>线 索</h3>
      <details v-for="c in scene.clues" :key="c.title">
        <summary>{{ c.title }} · {{ c.who }}</summary>
        <p>{{ c.detail }}</p>
      </details>
      <p v-if="scene.fallback" class="fog-muted">未取得有效的模型描写，本次按原剧本推进。</p>
    </template>
    <template v-else-if="desk === '夜航记录'">
      <h3>{{ scene.ending }}</h3>
      <p>{{ scene.reason }}</p>
      <button class="fog-row" @click="desk = '剧情脉络'">剧情图<Branch /></button>
      <button class="fog-row" @click="desk = '摘录'">保存这段文字<Quill /></button>
    </template>
    <StoryMap
      v-else-if="desk === '剧情脉络'"
      :run="run"
      :busy="!!busy"
      :hide-ending="!finished"
      @travel="travel"
    />
    <template v-else-if="desk === '摘录'">
      <button
        v-if="!run.clips.some((c) => c.id === scene.id)"
        class="fog-row"
        :disabled="!!busy"
        @click="update({ operation: 'clip', node_id: scene.id })"
      >
        摘录当前段落<Quill />
      </button>
      <article v-for="c in run.clips" :key="c.id">
        <h3>{{ c.ending || c.action || '序幕' }}</h3>
        <p>{{ excerpt(c) }}</p>
        <div class="fog-intents">
          <button @click="copy(c)">{{ copied === c.id ? '已复制' : '复制' }}</button>
          <button :disabled="!!busy" @click="update({ operation: 'unclip', node_id: c.id })">移除</button>
        </div>
      </article>
    </template>
    <form v-else-if="desk === '续演下一幕'" @submit.prevent="sequel">
      <button v-if="busy" type="button" @click="cancel">停止等待</button>
      <p>从次日的问询室开始自由演绎。AI 会读取这条分支的经历，另存为新一幕。</p>
      <label>你的打算<input v-model="goal" maxlength="110" placeholder="让故事自然发展" /></label>
      <label class="fog-row"
        >篇幅<select v-model="limit">
          <option v-for="n in turnLimits" :key="n" :value="n">{{ n ? n + ' 次' : '自然收束' }}</option>
        </select></label
      >
      <p v-if="preview.text">{{ preview.text }}</p>
      <button v-if="model" class="fog-main" :disabled="!!busy">{{ busy || '开始下一幕' }}</button>
      <router-link v-else class="fog-row" to="/play">前往剧本库配置模型<ChevronRight /></router-link>
    </form>
    <form v-else-if="desk === '自由行动'" @submit.prevent="propose">
      <label
        >你打算怎么做？
        <textarea
          v-model="words"
          maxlength="500"
          rows="3"
          autofocus
          :disabled="!!busy"
          @input="unmatched = false"
          :placeholder="scene.key === 'ask' ? '我可以用自己的名字担保吗？' : '说出你要采取的行动…'"
        />
      </label>
      <p class="fog-muted">
        {{
          unmatched
            ? '暂时做不到。换个说法，或试试现场的物件。'
            : 'AI 会在当前能做的事里寻找匹配。涉及发话和改灯时，你仍可先检查开关。'
        }}
      </p>
      <button class="fog-main" :disabled="!!busy || !words.trim()">{{ busy || '行动' }}</button>
    </form>
    <p v-if="error" role="alert">{{ error }}</p>
  </PlayDialog>
</template>

<script setup lang="ts">
import { computed, ref, watch, onBeforeUnmount } from 'vue'
import { useEventListener } from '@vueuse/core'
import {
  BookOpen,
  History,
  Menu,
  Settings,
  ChevronRight,
  ChevronLeft,
  Quill,
  Close,
  Branch,
  Back,
  Padlock,
} from '@/components/icons'
import { turnLimits, play, excerpt, type Run, type Choice } from '../api'
import { StoryMap, usePlayback } from '../usePlayback'
import PlayDialog from '../PlayDialog.vue'
import Scenery from './Scenery.vue'
import { sceneBeats, controls, airText, response, channel } from './story'

const props = defineProps<{ run: Run; model: string; still: boolean }>()
const emit = defineEmits<{
  changed: [Run]
  newRun: [Run]
  settings: []
  sound: ['horn' | 'click' | 'signal' | 'static']
}>()
const desk = ref('')
const scene = computed(() => props.run.scene)
const page = ref(0)
const beats = computed(() => sceneBeats(props.run))
const beat = computed(() => beats.value[page.value])
const lastLine = computed(() => page.value === beats.value.length - 1)
const finished = computed(() => !!scene.value.ending && !beat.value)
const choosing = computed(() => !scene.value.ending && !beat.value)
const finalTurn = computed(() => scene.value.turn === props.run.limit - 1)
const options = computed(() => controls(scene.value))
const selected = ref<Choice>()
const radio = computed(() => !!selected.value && !finalTurn.value)
const words = ref('')
const unmatched = ref(false)
const signalling = ref('')
const {
  preview,
  cancel,
  travel,
  error,
  busy,
  pendingChoice,
  goal,
  copied,
  limit,
  perform,
  update,
  act,
  sequel,
  copy,
} = usePlayback(
  props,
  (event, state) => (event === 'changed' ? emit('changed', state) : emit('newRun', state)),
  dismiss,
)

// The final shot stays on screen under the ending title, including its time.
const shot = computed(() => (finished.value ? beats.value.at(-1) : beat.value))
const picture = computed(() => {
  if (pendingChoice.value === 'ask') return 'child'
  if (pendingChoice.value === 'read') return 'letter'
  if (shot.value) return shot.value.image
  return finalTurn.value ? 'lamp' : radio.value ? 'radio' : 'room'
})
const place = computed(
  () =>
    ({
      loop: '东堤海面',
      rescue: '外港',
      home: '西堤码头',
      lamp: '引航灯台',
      radio: '雾港海事台',
    })[picture.value] || '雾港值班室',
)
const time = computed(
  () =>
    shot.value?.time ??
    (['morning', 'witness'].includes(picture.value)
      ? '翌日清晨'
      : scene.value.time === '翌日清晨'
        ? '21:49'
        : scene.value.time),
)
const audience = computed(() => {
  switch (channel[selected.value?.id || '']) {
    case '公频':
      return '全港都能听见'
    case '监听':
      return '仅接收 · 不发话'
    default:
      return '只有老周能听见'
  }
})
function has(id: string) {
  return scene.value.choices.some((c) => c.id === id && !c.locked)
}
function dismiss() {
  desk.value = ''
  error.value = ''
}
function openSettings() {
  dismiss()
  emit('settings')
}
function advance() {
  if (!beat.value || desk.value || busy.value) return
  page.value++
  if (beat.value?.image === 'radio' && beats.value[page.value - 1]?.image !== 'radio') emit('sound', 'static')
  else if (choosing.value && scene.value.turn) emit('sound', 'horn')
  else emit('sound', 'click')
}
function tune(choice = options.value[0]) {
  selected.value = choice
  emit('sound', finalTurn.value ? 'click' : 'static')
}
function putDown() {
  selected.value = undefined
  emit('sound', 'click')
}
let active = true
onBeforeUnmount(() => {
  active = false
})
watch(
  () => scene.value.id,
  () => {
    page.value = 0
    selected.value = undefined
    words.value = ''
    unmatched.value = false
    desk.value = ''
  },
)
async function commit(id: string) {
  if (busy.value || !choosing.value || signalling.value) return
  if (finalTurn.value) {
    if (!props.still) signalling.value = id
    emit('sound', id === 'west' ? 'signal' : 'click')
  } else emit('sound', 'click')
  const cue = signalling.value
    ? new Promise<void>((resolve) => setTimeout(resolve, id === 'west' ? 2400 : 850))
    : undefined
  await act(id, '', cue)
  signalling.value = ''
}
async function propose() {
  if (!words.value.trim() || busy.value) return
  let direct = ''
  await perform('正在理解你的行动…', async () => {
    const proposal = await play.propose(props.run, words.value.trim())
    const match = proposal.choice
    unmatched.value = !match
    if (!match || !active) return
    dismiss()
    if (channel[match.id]) tune(match)
    else direct = match.id
  })
  if (direct && active) await commit(direct)
}
useEventListener(window, 'keydown', (e) => {
  if (desk.value || document.querySelector('dialog[open]') || busy.value || e.repeat) return
  if (e.key === 'Escape') {
    if (selected.value) putDown()
    else desk.value = '游戏菜单'
  } else if (
    (e.code === 'Space' || e.key === 'Enter') &&
    beat.value &&
    !(e.target instanceof HTMLElement && e.target.closest('button,a,input,textarea'))
  ) {
    e.preventDefault()
    advance()
  }
})
</script>

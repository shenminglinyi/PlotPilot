<template>
  <div class="play-stage" :class="{ campaign: scene.board }">
    <GameStatus
      v-if="scene.board"
      :source="run.source"
      :scene="scene"
      :board="scene.board"
      :busy="!!busy"
      :targets="targets"
      @talk="talk"
    />
    <article class="play-page">
      <header class="stage-line">
        <span>{{ scene.location }}</span>
        <i v-if="scene.time" />
        <span v-if="scene.time">{{ scene.time }}</span>
      </header>
      <div :key="scene.id" class="play-beat">
        <div v-if="advancing && !desk" class="stage-goal">{{ nextAction }}</div>
        <div v-else-if="!scene.turn && !scene.board" class="stage-goal">
          {{ run.source.role }} · {{ run.source.goal }}
        </div>
        <div v-else-if="scene.action" class="stage-goal">{{ scene.action }}</div>
        <PlayWait
          v-if="advancing && !desk"
          phase="turn"
          :writing="!!preview.text"
          :delayed="delayed"
          :cancellable="run.mode === 'open'"
          @cancel="cancel"
        />
        <div
          v-if="!advancing || preview.text || desk"
          class="scene-prose"
          aria-live="polite"
          :aria-busy="!!busy"
        >
          <template v-if="lines?.length">
            <div v-for="line in lines" :key="line.name" class="spoken-line">
              <small>{{ line.name }}</small>
              <p>{{ line.text }}</p>
            </div>
          </template>
          <template v-else>
            <p v-for="(line, i) in (preview.text && !desk ? preview.text : scene.text).split(/\n+/)" :key="i">
              {{ line }}
            </p>
          </template>
        </div>
        <div v-if="scene.ending" class="play-finale">
          <h2>终幕 · {{ scene.ending }}</h2>
          <p>{{ scene.reason }}</p>
          <div class="play-actions">
            <button class="begin" @click="desk = 'sequel'" :disabled="!!busy">
              续演下一幕 <ArrowRight />
            </button>
            <button :disabled="!!busy" @click="resume(run.path[0])"><Refresh /> 从头再选</button>
          </div>
        </div>
        <template v-else-if="!advancing">
          <p v-if="scene.dispatch" class="world-news"><World />{{ scene.dispatch }}</p>
          <EventChoices
            v-if="scene.choices.length"
            :focus="focus"
            @update:focus="chooseEvent"
            :run="run"
            :busy="!!busy"
            @choose="act($event)"
          />
          <button
            v-for="past in pastActions"
            :key="past.id"
            class="replay-action"
            :disabled="!!busy"
            :title="past.action"
            @click="resume(past.id)"
          >
            <History /> 回看<span>{{ past.ending ? '终幕 · ' + past.ending : past.action }}</span>
          </button>
          <form class="play-compose" @submit.prevent="submitAction">
            <button
              v-if="recipient"
              type="button"
              class="talk-to"
              aria-label="取消对话对象"
              @click="talk('')"
            >
              <span>{{ recipient }}</span> <Close />
            </button>
            <Quill v-else />
            <input
              ref="composer"
              v-model="action"
              :placeholder="
                recipient
                  ? targets.length === 2 ? '想对他们说什么？' : '想对这个人说什么？'
                  : focus
                    ? '在「' + focus + '」中另想办法…'
                    : '写下你想说的话、想做的事…'
              "
              :disabled="!!busy"
              :maxlength="500 - prefix.length"
              aria-label="自由行动"
            />
            <button aria-label="执行行动" type="submit" :disabled="!!busy || !action.trim()">
              <ArrowUp />
            </button>
          </form>
        </template>
        <div v-if="error && !desk" class="play-error" role="alert">{{ error }}</div>
        <footer class="stage-footer">
          <button v-if="scene.parent" :disabled="!!busy" @click="resume(scene.parent)"><Back />上一步</button>
          <button
            :disabled="!!busy"
            @click="clipped ? (desk = 'drafts') : update({ operation: 'clip', node_id: scene.id })"
          >
            <Check v-if="clipped" /><Bookmark v-else />{{ clipped ? '已摘录' : '摘录' }}
          </button>
          <button
            v-if="!scene.ending && scene.turn && !run.limit"
            :disabled="!!busy"
            @click="desk = 'finish'"
          >
            <Flag />收束
          </button>
          <small v-if="!busy">{{ run.limit ? scene.turn + ' / ' + run.limit + ' · ' : '' }}已自动保存</small>
        </footer>
      </div>
    </article>
    <PlayDialog
      v-if="desk"
      :key="desk"
      class="play-modal"
      :class="{ 'with-map': desk === 'history' }"
      :title="deskTitle || '入戏'"
      :busy="!!busy"
      @close="desk = ''"
    >
      <StageNotes
        v-if="desk === 'notes'"
        :run="run"
        :model="model"
        @original="desk = 'original'"
        @settings="settings"
      />
      <StoryMap v-else-if="desk === 'history'" :run="run" :busy="!!busy" @travel="travel" />
      <div v-else-if="desk === 'drafts'" class="play-drafts">
        <div class="play-empty" v-if="!run.clips.length">
          <Quill :size="30" />
          <p>在喜欢的段落旁点「摘录」，就能带走这一幕。</p>
        </div>
        <section v-for="c in run.clips" :key="c.id">
          <b>{{ c.ending || c.action || '序幕' }}</b>
          <p class="scene-prose">{{ excerpt(c) }}</p>
          <div class="play-actions">
            <button class="pp-button" @click="copy(c)">
              <Copy />
              {{ copied === c.id ? '已复制' : '复制' }}
            </button>
            <button
              class="pp-button"
              :disabled="!!busy"
              @click="update({ operation: 'unclip', node_id: c.id })"
            >
              移除
            </button>
            <router-link
              v-if="run.source.novel_id"
              class="pp-button primary"
              :to="{
                name: 'Chapter',
                params: { slug: run.source.novel_id, id: run.source.number },
                query: { playRun: run.id, clip: c.id },
              }"
            >
              送回本章
              <ArrowRight />
            </router-link>
          </div>
        </section>
      </div>
      <div v-else-if="desk === 'original'">
        <small>{{ run.source.chapter }} · 入戏时的原文</small>
        <p class="scene-prose">{{ run.source.text }}</p>
      </div>
      <form v-else-if="desk === 'finish'" class="play-form" @submit.prevent="end">
        <p>顺着这条路线写到结局。结束后仍可回到任意一步，或另开一幕。</p>
        <label>最后的行动<input v-model="last" maxlength="500" placeholder="留空，让事情自然发展" /></label>
        <button class="pp-button primary" :disabled="!!busy">写下结局</button>
      </form>
      <template v-else-if="desk === 'sequel' && busy">
        <PlayWait phase="sequel" :writing="!!preview.text" :delayed="delayed" @cancel="cancel" />
        <p v-if="preview.text" class="scene-prose">{{ preview.text }}</p>
      </template>
      <form v-else-if="desk === 'sequel'" class="play-form" @submit.prevent="sequel">
        <p>从「{{ scene.ending }}」之后开始。AI 会读取这条路线的经历、人物和线索，创建一份独立的新存档。</p>
        <fieldset :disabled="!!busy">
          <label>
            接下来想做什么？
            <input v-model="goal" :maxlength="110" placeholder="留空让剧情自然发展" />
          </label>
          <label>
            行动上限
            <select v-model="limit">
              <option v-for="n in turnLimits" :key="n" :value="n">
                {{ n ? '最多 ' + n + ' 次' : '不限次数' }}
              </option>
            </select>
          </label>
        </fieldset>
        <button v-if="model" class="pp-button primary">开始下一幕</button>
        <button v-else type="button" class="pp-button" @click="settings">
          先配置模型
          <ArrowRight />
        </button>
      </form>
      <p v-if="error" class="play-error" role="alert">{{ error }}</p>
    </PlayDialog>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import GameStatus from './GameStatus.vue'
import EventChoices from './EventChoices.vue'
import StageNotes from './StageNotes.vue'
import PlayDialog from './PlayDialog.vue'
import PlayWait from './PlayWait.vue'
import {
  ArrowRight,
  ArrowUp,
  Back,
  Bookmark,
  Check,
  Close,
  Flag,
  History,
  Copy,
  Quill,
  World,
  Refresh,
} from '@/components/icons'
import { StoryMap, usePlayback } from './usePlayback'
import { turnLimits, excerpt, type Run } from './api'

const props = defineProps<{ run: Run; model: string }>()
const emit = defineEmits<{ changed: [Run]; newRun: [Run]; settings: []; advance: [] }>()
const desk = defineModel<string>('desk', { required: true })
const scene = computed(() => props.run.scene)
const pastActions = computed(() =>
  props.run.history
    .filter(
      (n) => n.parent === scene.value.id && !n.key && !scene.value.choices.some((c) => c.title === n.action),
    )
    .slice(-2),
)
const clipped = computed(() => props.run.clips.some((c) => c.id === scene.value.id))
const deskTitle = computed(
  () =>
    ({
      notes: '手记',
      history: '剧情脉络',
      drafts: '本局草稿',
      original: '查看原文',
      sequel: '续演下一幕',
      finish: '收束这一幕',
    })[desk.value],
)
const action = ref('')
const focus = ref('')
const composer = ref<HTMLInputElement>()
const targets = ref<string[]>([])
const recipient = computed(() => targets.value.join('、'))
const prefix = computed(() =>
  recipient.value ? '对' + recipient.value + '说：' : focus.value ? '【' + focus.value + '】' : '',
)
function talk(name: string) {
  if (!name) targets.value = []
  else if (targets.value.includes(name)) targets.value = targets.value.filter((n) => n !== name)
  else if (scene.value.board?.meters.length) targets.value = [name]
  else if (targets.value.length < 2) targets.value.push(name)
  focus.value = ''
  composer.value?.focus({ preventScroll: true })
  composer.value?.scrollIntoView({ block: 'center' })
}
function chooseEvent(name: string) {
  targets.value = []
  focus.value = name
}
function submitAction() {
  const text = action.value.trim()
  if (!text) return
  const choice =
    !recipient.value &&
    scene.value.choices.find((c) => c.title === text && (!focus.value || c.event === focus.value))
  if (choice) void act(choice.id)
  else void act('', prefix.value + text)
}
const {
  finish,
  preview,
  delayed,
  cancel,
  advancing,
  travel,
  error,
  busy,
  pendingChoice,
  goal,
  copied,
  limit,
  update,
  act,
  resume,
  sequel,
  copy,
} = usePlayback(
  props,
  (event, state) => (event === 'changed' ? emit('changed', state) : emit('newRun', state)),
  () => {
    desk.value = ''
  },
)
const lines = computed(() => advancing.value && !desk.value ? preview.value.lines : scene.value.lines)
const nextAction = computed(() =>
  pendingChoice.value
    ? scene.value.choices.find((c) => c.id === pendingChoice.value)?.title
    : action.value.trim()
      ? prefix.value + action.value.trim()
      : '故事继续',
)
const last = ref('')

function end() {
  desk.value = ''
  chooseEvent('')
  action.value = last.value.trim()
  void finish(action.value)
}
watch(
  () => desk.value,
  (d) => {
    if (d === 'finish') last.value = action.value
  },
)
watch(advancing, (v) => {
  if (v) emit('advance')
})
watch(
  () => scene.value.id,
  () => {
    action.value = ''
    focus.value = ''
    targets.value = []
  },
)
function settings() {
  desk.value = ''
  emit('settings')
}
</script>

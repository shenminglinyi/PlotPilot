<template>
  <main
    ref="stage"
    class="fog"
    :class="{ 'fog-still': still, 'fog-large': large }"
    @pointerdown.capture="unlock"
    @keydown.capture="unlock"
  >
    <NightWatch
      v-if="run"
      :key="run.id"
      :run="run"
      :model="library.model"
      :still="still"
      @changed="emit('changed', $event)"
      @new-run="emit('newRun', $event)"
      @sound="effect"
      @settings="panel = '设置'"
    >
      <template #tools><SoundSwitch v-model="enabled" /></template>
    </NightWatch>
    <template v-else>
      <Scenery image="title" :still="still" />
      <header class="fog-bar">
        <router-link to="/play"><ChevronLeft :size="18" />剧本库</router-link>
        <SoundSwitch v-model="enabled" />
      </header>
      <section class="fog-start">
        <h1><img :src="art('ink')" alt="雾港来信" /></h1>
        <div class="fog-legend">LETTERS FROM THE FOG</div>
        <nav aria-label="主菜单">
          <button v-if="ongoing" class="fog-main" @click="load(ongoing.id)" :disabled="busy">继续值班</button>
          <button :class="{ 'fog-main': !ongoing }" @click="start" :disabled="busy">
            {{ busy ? '正在开场' : '开始游戏' }}
          </button>
          <button @click="panel = '值班记录'" :disabled="busy">值班记录</button>
          <button @click="panel = '设置'" :disabled="busy">设置</button>
        </nav>
        <p v-if="error" role="alert">{{ error }}</p>
      </section>
      <div class="fog-footnote">第一章<span />夜航灯</div>
    </template>
    <PlayDialog v-if="panel" :title="panel" @close="panel = ''">
      <template v-if="panel === '设置'">
        <label class="fog-row">环境音效<input type="checkbox" v-model="enabled" /></label>
        <label class="fog-row">减少动态效果<input type="checkbox" v-model="still" /></label>
        <label class="fog-row">大号对白<input type="checkbox" v-model="large" /></label>
        <button v-if="canExpand" class="fog-row" @click="expand">
          {{ fullscreen ? '退出全屏' : '全屏显示' }}<Expand />
        </button>
        <template v-if="!run">
          <label class="fog-row">改灯须经老周核准<input type="checkbox" v-model="strict" /></label>
          <label v-if="library.model" class="fog-row"
            >启用 AI 演绎<input type="checkbox" v-model="guided"
          /></label>
          <p class="fog-muted">
            {{
              guided
                ? '本局行动和当前场景会发送到已配置的模型，结局由你的行动决定。'
                : '离线剧情，所有结局均可达成。'
            }}
          </p>
        </template>
        <p class="fog-muted">点击画面或按空格推进对白，按 Esc 返回。每次行动后自动存档。</p>
      </template>
      <template v-else>
        <p v-if="!saves.length">今夜还没有人值班。</p>
        <button v-for="item in saves" :key="item.id" class="fog-row" @click="load(item.id)" :disabled="busy">
          <span
            >{{ item.ending || (item.turn ? '第' + '一二三'[item.turn] + '声雾笛' : '序幕') }}
            <small>{{ new Date(item.updated_at).toLocaleString('zh-CN') }}</small></span
          >
          <ChevronRight />
        </button>
      </template>
      <p role="alert" v-if="error">{{ error }}</p>
    </PlayDialog>
  </main>
</template>

<script setup lang="ts">
import { computed, ref, onBeforeUnmount } from 'vue'
import { useStorage, usePreferredReducedMotion, useFullscreen } from '@vueuse/core'
import { ChevronLeft, ChevronRight, Expand } from '@/components/icons'
import { formatApiError } from '@/utils/apiError'
import { play, type Library, type Run } from '../api'
import NightWatch from './NightWatch.vue'
import PlayDialog from '../PlayDialog.vue'
import SoundSwitch from './SoundSwitch.vue'
import Scenery from './Scenery.vue'
import { art } from './story'
import { useHarborSound } from './ambience'
import './fog.css'

const props = defineProps<{ library: Library; run?: Run }>()
const emit = defineEmits<{ changed: [Run]; newRun: [Run] }>()
const panel = ref('')
const stage = ref<HTMLElement>()
const { enabled, unlock, effect } = useHarborSound()
const { isSupported: canExpand, toggle: expand, isFullscreen: fullscreen } = useFullscreen(stage)
const still = useStorage('fog.still', usePreferredReducedMotion().value === 'reduce')
const large = useStorage('fog.large', false)
const strict = useStorage('fog.strict', false)
const useModel = useStorage('fog.guided', true)
const guided = computed({
  get: () => !!props.library.model && useModel.value,
  set: (value) => {
    useModel.value = value
  },
})
const saves = computed(() => props.library.runs.filter((r) => r.sample && r.act === 1 && r.mode !== 'open'))
const ongoing = computed(() => saves.value.find((r) => !r.ending))
const busy = ref(false)
const error = ref('')
let active = true
onBeforeUnmount(() => {
  active = false
})

async function load(id?: string) {
  if (busy.value) return
  error.value = ''
  busy.value = true
  effect('click')
  try {
    const state = id
      ? await play.resume(id)
      : await play.create({
          kind: 'sample',
          mode: guided.value ? 'guided' : 'offline',
          strict: strict.value,
        })
    if (active) {
      panel.value = ''
      effect('horn')
      emit('newRun', state)
    }
  } catch (e) {
    error.value = formatApiError(e, '没能打开这份值班记录，请重试。')
  } finally {
    busy.value = false
  }
}
function start() {
  void load()
}
</script>

<template>
  <HarborGame
    v-if="harbor && library && !error"
    :library="library"
    :run="run"
    @changed="accept"
    @new-run="openRun"
  />
  <div v-else-if="!library && !error && route.params.id" class="story-load">正在取回故事…</div>
  <div v-else class="play-view" :data-vista="vista">
    <header class="play-header" :class="{ scrolled }">
      <div class="play-brand">
        <router-link class="brand-home" to="/" aria-label="返回书架" title="返回书架">
          <BrandMark :size="30" />
          <Back />
        </router-link>
        <router-link to="/play" class="play-name">入戏</router-link>
        <template v-if="run">
          <span class="play-slash">/</span>
          <span class="book-name">{{ run.source.book }}</span>
        </template>
      </div>
      <div class="play-tools">
        <template v-if="run">
          <button v-if="run.scene.journey" class="pp-button phone-tool" @click="desk = 'phone'">
            <PhoneIcon />
            手机
            <b v-if="unread.length" class="phone-count">{{ unread.length }}</b>
          </button>
          <button class="pp-button" @click="desk = 'notes'">
            <BookOpen />
            手记
          </button>
          <button class="pp-button" @click="desk = 'history'">
            <Branch />
            剧情图
          </button>
          <button class="pp-button" @click="desk = 'drafts'">
            <Quill />
            草稿{{ run.clips.length ? ' ' + run.clips.length : '' }}
          </button>
          <button class="pp-link" title="返回剧本库" aria-label="返回剧本库" @click="$router.push('/play')">
            <LibraryIcon />
          </button>
        </template>
        <template v-else>
          <button class="pp-button ai-control" @click="modelPanel?.open()">
            <Pilot />
            {{ library?.model || 'AI 控制台' }}
            <ChevronDown :size="14" />
          </button>
        </template>
        <GlobalLLMEntryButton ref="modelPanel" appearance="topbar" @closed="reloadLibrary" />
      </div>
    </header>
    <main ref="scrollArea" class="play-scroll" @scroll.passive="scrolled = !!scrollArea?.scrollTop">
      <Backdrop :vista="vista" :weather="run?.scene.weather || (run ? 'still' : 'fireflies')" />
      <div v-if="error" class="play-error" role="alert">
        <span>{{ error }}</span>
        <button class="pp-button" @click="load()">重新读取</button>
      </div>
      <PlayStage
        v-if="run"
        :key="run.id"
        v-model:desk="desk"
        @advance="scrollArea?.scrollTo(0, 0)"
        :run="run"
        :model="library?.model || ''"
        @changed="accept"
        @new-run="openRun"
        @settings="modelPanel?.open()"
      />
      <PlayLibrary
        v-else-if="library && !route.params.id"
        :library="library"
        @vista="openingVista = $event"
        @start="openRun"
        @settings="modelPanel?.open()"
      />
      <div v-else-if="!error" class="play-wait">
        <Spinner />
        正在取回故事…
      </div>
    </main>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch, nextTick } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import BrandMark from '@/components/brand/BrandMark.vue'
import GlobalLLMEntryButton from '@/components/global/GlobalLLMEntryButton.vue'
import {
  BookOpen,
  Back,
  Library as LibraryIcon,
  Branch,
  Quill,
  Pilot,
  ChevronDown,
  Spinner,
} from '@/components/icons'
import { formatApiError } from '@/utils/apiError'
import { play, type Run, type Library, type Vista } from './api'
import PlayLibrary from './PlayLibrary.vue'
import PlayStage from './PlayStage.vue'
import PhoneIcon from './PhoneIcon.vue'
import { usePhoneInbox } from './phoneInbox'
import HarborGame from './harbor/HarborGame.vue'
import Backdrop from './Backdrop.vue'
import './play.css'

const route = useRoute()
const router = useRouter()
const scrollArea = ref<HTMLElement>()
const scrolled = ref(false)
const modelPanel = ref<InstanceType<typeof GlobalLLMEntryButton>>()
const library = ref<Library>()
const run = ref<Run>()
const { unread } = usePhoneInbox(() => run.value?.scene.journey)
const openingVista = ref<Vista>('ink')
const vista = computed(() => run.value?.scene.vista || (run.value ? 'ink' : openingVista.value))
const error = ref('')
const desk = ref('')
const harbor = computed(
  () => route.params.id === 'harbor' || (run.value?.source.sample && run.value.mode !== 'open'),
)
let epoch = 0
let created: Run | undefined

async function reloadLibrary() {
  try {
    library.value = await play.library()
  } catch (e) {
    error.value = formatApiError(e, '读取本地剧本失败')
  }
}
async function load() {
  const ticket = ++epoch
  if (route.name !== 'Play') return
  const uid = String(route.params.id || '')
  scrolled.value = false
  openingVista.value = 'ink'
  desk.value = ''
  error.value = ''
  const fresh = created?.id === uid ? created : undefined
  created = undefined
  run.value = fresh
  scrollArea.value?.scrollTo(0, 0)
  if (fresh && library.value) return
  if (uid && uid !== 'harbor') library.value = undefined
  try {
    const [shelf, state] = await Promise.all([
      play.library(),
      uid && uid !== 'harbor' ? play.resume(uid) : undefined,
    ])
    if (ticket !== epoch) return
    library.value = shelf
    run.value = state
  } catch (e) {
    if (ticket === epoch) error.value = formatApiError(e, '暂时无法读取这个故事')
  }
}
function accept(state: Run) {
  if (run.value?.id !== state.id) return
  const changed = state.scene.id !== run.value.scene.id
  run.value = state
  if (changed) void nextTick(() => scrollArea.value?.scrollTo(0, 0))
}
function openRun(state: Run) {
  created = state
  void router.push({ name: 'Play', params: { id: state.id } })
}
watch(() => route.fullPath, load, { immediate: true })
</script>

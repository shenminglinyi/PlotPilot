<template>
  <section class="story-map" :class="{ horizontal }">
    <div class="map-bar">
      <span>{{ tree.nodes.length }} 个场景 · {{ endings }} 处结局</span>
      <div>
        <button aria-label="缩小" @click="flow.zoomOut()"><Minus /></button>
        <button aria-label="放大" @click="flow.zoomIn()"><Plus /></button>
        <button @click="locate"><Target />当前</button>
        <button @click="overview"><Focus />全图</button>
      </div>
    </div>
    <div class="map-canvas">
      <VueFlow
        v-if="!loading"
        :id="flow.id"
        :nodes="tree.nodes"
        :edges="tree.edges"
        :nodes-draggable="false"
        :nodes-connectable="false"
        :elements-selectable="false"
        :nodes-focusable="false"
        :edges-focusable="false"
        :min-zoom="0.025"
        :max-zoom="1.5"
        :delete-key-code="null"
        @nodes-initialized="initialView"
      >
        <Background :gap="22" :size="1" pattern-color="#c1dce01c" />
        <template #node-moment="{ data }">
          <Handle v-if="data.parent" :position="horizontal ? Position.Left : Position.Top" type="target" />
          <button
            class="moment nodrag nopan"
            :class="{ lit: tree.path.has(data.id), end: ending(data) }"
            :aria-current="run.scene.id === data.id ? 'step' : undefined"
            :aria-pressed="selected === data.id"
            @click="selected = data.id"
            @focus="focusNode(data.id)"
          >
            <span class="moment-meta"
              ><Flag v-if="ending(data)" :size="13" />{{
                data.turn
                  ? ending(data)
                    ? '结局'
                    : '第 ' + data.turn + ' 步'
                  : '第 ' + data.owner.act + ' 幕 · 序幕'
              }}</span
            >
            <strong>{{ ending(data) || data.action || data.location }}</strong>
            <i v-if="run.scene.id === data.id">现在</i>
          </button>
          <Handle :position="horizontal ? Position.Right : Position.Bottom" type="source" />
        </template>
      </VueFlow>
      <span v-else role="status">正在展开剧情…</span>
    </div>
    <div class="map-card" v-if="point">
      <div>
        <span>{{ point.location }} · {{ point.time }}</span>
        <strong
          >{{ point.action || '序幕'
          }}<template v-if="ending(point)"> · {{ ending(point) }}</template></strong
        >
      </div>
      <button :disabled="busy" @click="$emit('travel', point.owner, point.id)">
        {{ selected === run.scene.id ? '继续阅读' : '回到这里' }}<ArrowRight />
      </button>
    </div>
    <div v-if="error" class="play-error" role="alert">{{ error }}</div>
    <div v-else-if="untried.length" class="map-hint">还可以尝试 · {{ untried.join(' / ') }}</div>
    <div v-else class="map-hint">亮线标出当前路线。回看已走过的场景无需再次生成。</div>
  </section>
</template>

<script setup lang="ts">
import { useMediaQuery } from '@vueuse/core'
import { computed, onMounted, ref, shallowRef, watch, nextTick } from 'vue'
import { VueFlow, Position, Handle, useVueFlow } from '@vue-flow/core'
import { Background } from '@vue-flow/background'
import '@vue-flow/core/dist/style.css'
import { Plus, Minus, Target, Focus, Flag, ArrowRight } from '@/components/icons'
import { play, type Run, type StoryAct } from './api'
import { storyTree } from './storyTree'

const props = defineProps<{ run: Run; busy: boolean; hideEnding?: boolean }>()
defineEmits<{ travel: [StoryAct, string] }>()
const flow = useVueFlow('story-' + props.run.id)
const horizontal = useMediaQuery('(min-width: 761px) and (min-aspect-ratio: 6/5)')
const selected = ref(props.run.scene.id)
const acts = shallowRef<StoryAct[]>([])
const tree = computed(() => storyTree(acts.value, props.run.scene.id, horizontal.value))
const point = computed(() => tree.value.points.get(selected.value))
const loading = ref(true)
const error = ref('')
const ending = (p: StoryAct['history'][number]) =>
  props.hideEnding && p.id === props.run.scene.id ? '' : p.ending
const endings = computed(() => tree.value.nodes.filter((n) => n.data && ending(n.data)).length)
const untried = computed(() =>
  props.run.mode === 'open' && props.run.scene.id === selected.value
    ? props.run.scene.choices
        .filter((c) => !props.run.replays.includes(c.id) && !c.locked)
        .map((c) => c.title)
    : [],
)
function overview() {
  void flow.fitView({ padding: 0.075, maxZoom: 1 })
}
function center(id: string) {
  const n = tree.value.nodes.find((n) => n.id === id)
  if (n) void flow.setCenter(n.position.x + 72, n.position.y + (horizontal.value ? 46 : 31), { zoom: 1 })
}
function locate() {
  selected.value = props.run.scene.id
  center(selected.value)
}
function focusNode(id: string) {
  if (document.activeElement?.matches(':focus-visible')) center(id)
}
function initialView() {
  const height = Math.max(...tree.value.nodes.map((n) => n.position.y)) + 92
  const width = Math.max(...tree.value.nodes.map((n) => n.position.x)) + 144
  const { height: h, width: w } = flow.dimensions.value
  if (height * 0.63 > h || width * 0.63 > w) locate()
  else overview()
}
watch(horizontal, async () => {
  await nextTick()
  overview()
})
onMounted(async () => {
  try {
    acts.value = await play.storyline(props.run.id)
  } catch {
    const { id, version, history, source } = props.run
    acts.value = [{ id, version, history, act: source.act || 1, origin: '' }]
    error.value = '续演记录暂时无法读取，仅显示本幕。'
  } finally {
    loading.value = false
  }
})
</script>

<style scoped>
.story-map {
  --faint: var(--muted, #aabec1);
  --film: var(--night, #0a1c26);
  font: var(--type-body);
  color: var(--ivory);
}
.map-bar,
.map-bar > div,
.map-card,
.story-map .map-card button,
.story-map .map-bar button {
  display: flex;
  align-items: center;
}
.map-bar,
.map-card {
  justify-content: space-between;
  gap: 10px;
}
.map-bar,
.map-hint,
.map-card span,
.moment-meta,
.story-map .map-bar button {
  font: var(--type-label);
  color: var(--faint);
}
.map-bar {
  margin-bottom: 6px;
  flex-wrap: wrap;
  gap: 3px;
}
.story-map .map-bar button {
  min-width: 32px;
  padding: 0 6px;
  gap: 4px;
  min-height: 32px;
}
.map-canvas {
  display: grid;
  grid-template-rows: 100%;
  height: clamp(156px, calc(90dvh - 248px), 610px);
  background: radial-gradient(ellipse at center, #465b6529, transparent), #02091259;
  border: 1px solid var(--rule);
  border-radius: 10px;
  overflow: hidden;
  isolation: isolate;
}
.map-canvas > span {
  margin: auto;
}
.story-map .moment {
  pointer-events: auto;
  width: 144px;
  height: 62px;
  border: 1px solid #516571;
  background: var(--film);
  display: grid;
  align-content: center;
  gap: 4px;
  text-align: left;
  justify-content: stretch;
  padding: 0 12px;
  position: relative;
  border-radius: 10px;
}
.story-map .moment.lit {
  border-color: color-mix(in srgb, var(--gold) 60%, var(--film));
}
.story-map .moment.end {
  border-radius: 20px;
}
.story-map .moment:is([aria-pressed='true'], :hover) {
  border-color: var(--gold);
  background: color-mix(in srgb, var(--gold) 12%, var(--film));
  box-shadow: 0 0 18px #fada9214;
}
.moment i {
  position: absolute;
  right: 14px;
  top: 8px;
  font: var(--type-label);
  color: var(--gold);
}
.moment strong,
.moment-meta {
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
  min-width: 0;
}
.moment-meta {
  max-width: 116px;
}
.horizontal .moment {
  height: 92px;
}
.horizontal .moment-meta {
  align-self: start;
}
.horizontal .moment i {
  top: 11px;
}
.horizontal .moment strong {
  align-self: start;
  white-space: normal;
  line-height: var(--line-height-ui);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  height: 3.1em;
}
@media (max-width: 560px) {
  .map-card {
    flex-wrap: wrap;
  }
  .map-card > div {
    width: 100%;
  }
  .map-card strong {
    max-height: 3.6em;
  }
  .map-canvas {
    height: clamp(148px, calc(88dvh - 328px), 540px);
  }
}
.moment-meta svg {
  vertical-align: middle;
  margin-right: 4px;
}
.story-map :deep(.vue-flow__handle) {
  opacity: 0;
  pointer-events: none;
}
.story-map :deep(.vue-flow__node-moment) {
  cursor: default;
}
.map-card {
  margin-top: 14px;
}
.map-card strong {
  display: block;
  margin-top: 4px;
  max-height: 5em;
  overflow: auto;
  overflow-wrap: anywhere;
}
.story-map .map-card button {
  color: var(--gold);
  gap: 6px;
  white-space: nowrap;
  flex: none;
}
.map-hint {
  margin-top: 9px;
  overflow-wrap: anywhere;
}
</style>

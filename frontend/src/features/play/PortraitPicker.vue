<template>
  <div class="phone-body portrait-studio" :class="{ browsing: !bitmap }">
    <div v-if="bitmap" class="crop-tools">
      <canvas ref="crop" width="512" height="512" aria-label="头像取景" @pointerdown="beginDrag"
        @pointermove="drag" @lostpointercapture="dragging = false" />
      <small>拖动调整位置，框内为头像预览</small>
      <label>缩放 <input type="range" min="1" max="4" step=".01" v-model.number="zoom" /></label>
      <label>水平 <input type="range" min="0" max="1" step=".001" v-model.number="x" :disabled="bounds.width === 0" /></label>
      <label>垂直 <input type="range" min="0" max="1" step=".001" v-model.number="y" :disabled="bounds.height === 0" /></label>
      <div class="portrait-tools">
        <button @click="resetCrop"><Refresh /> 重置位置</button>
        <button @click="cancelCrop">返回图库</button>
      </div>
    </div>
    <template v-else>
      <div class="studio-preview">
        <img v-if="picture" :src="picture" alt="头像预览" />
        <div v-else class="pending-portrait">{{ Array.from(name || '我')[0] }}</div>
        <div class="grow">
          <small v-if="card">{{ chosen ? '自选' : '模型选定' }} · {{ card.theme }} · {{ card.gender }} · {{ card.age }}</small>
          <small v-else-if="!name && (!chosen || chosen === 'initial')">主角头像</small>
          <small v-else>{{ chosen ? '自定义 · 本地图片' : '下次生成剧情时由模型选图' }}</small>
          <h3>{{ previewTitle }}</h3>
          <small v-if="card" class="style-tags">{{ card.tags.join(' · ') }}</small>
          <div class="portrait-tools">
            <button @click="randomize"><Refresh /> 随机</button>
            <button v-if="!name" :aria-pressed="chosen === 'initial'" @click="chosen = 'initial'">文字头像</button>
            <button v-if="chosen && (name || automatic)" @click="restore">{{ automatic ? '恢复模型选择' : '清除自选' }}</button>
          </div>
        </div>
      </div>
      <div class="portrait-themes" role="group" aria-label="头像分类">
        <button v-for="t in themes" :key="t" :aria-pressed="theme === t" @click="theme = t">{{ t }}</button>
      </div>
      <div class="portrait-grid" :key="theme">
        <button v-for="p in collection" :key="p.id" type="button" :aria-label="p.title" :title="p.title"
          :aria-pressed="p.id === preview" @click="chosen = p.id">
          <img :src="p.url" alt="" decoding="async" />
          <span v-if="p.id === preview"><Check :size="15" /></span>
        </button>
      </div>
    </template>
    <input hidden type="file" ref="file" accept="image/png,image/jpeg,image/webp" aria-label="选择本地图片" @change="upload" />
  </div>
  <div class="phone-bottom portrait-save">
    <p class="play-error" v-if="problem" role="alert">{{ problem }}</p>
    <div>
      <button :disabled="busy" @click="file?.click()"><Upload /> {{ bitmap ? '重新选择' : '上传图片' }}</button>
      <button class="begin" :disabled="busy || (!name && !preview && !bitmap)" @click="save">
        {{ name ? '保存头像' : '使用头像' }} <Check />
      </button>
    </div>
    <small class="phone-footnote">{{ name ? '仅保存在此浏览器，随本故事的各幕共用' : '图库选择随存档保留，上传的图片仅保存在此浏览器' }}</small>
  </div>
</template>
<script setup lang="ts">
import { computed, onUnmounted, ref, shallowRef, watchEffect } from 'vue'
import { Check, Refresh, Upload } from '@/components/icons'
import { byId, portraits, themes } from './portraitCatalog'
import { usePortraitImage } from './portraits'

const props = defineProps<{
  name: string
  initial?: string
  automaticId?: string
  commit: (value: string) => Promise<void>
}>()
const automatic = byId.get(props.automaticId ?? '')
const chosen = ref(props.initial || '')
const preview = computed(() => chosen.value || automatic?.id || '')
const picture = usePortraitImage(() => preview.value)
const card = computed(() => byId.get(preview.value))
const previewTitle = computed(() => {
  if (card.value) return card.value.title
  if (chosen.value === 'initial') return '文字头像'
  if (chosen.value) return '我的图片'
  return props.name ? '待匹配' : '选一张你的头像'
})
const theme = ref(card.value?.theme ?? automatic?.theme ?? themes[0])
const collection = computed(() => portraits.filter(p => p.theme === theme.value))
const problem = ref('')
const busy = ref(false)
const file = ref<HTMLInputElement>()
const bitmap = shallowRef<ImageBitmap>()
const crop = ref<HTMLCanvasElement>()
const zoom = ref(1)
const x = ref(0.5)
const y = ref(0.5)

function restore() {
  chosen.value = ''
  theme.value = automatic?.theme ?? theme.value
}
function randomize() {
  const pool = collection.value.filter(p => p.id !== preview.value)
  chosen.value = pool[Math.floor(Math.random() * pool.length)].id
}
function resetCrop() {
  zoom.value = 1
  x.value = y.value = .5
}
function cancelCrop() {
  bitmap.value?.close()
  bitmap.value = undefined
}
let disposed = false
onUnmounted(() => {
  disposed = true
  cancelCrop()
})
async function upload() {
  const image = file.value?.files?.[0]
  if (!image || !file.value) return
  file.value.value = ''
  if (!['image/jpeg', 'image/png', 'image/webp'].includes(image.type) || image.size > 12 * 1024 ** 2) {
    problem.value = '请选择不超过 12 MB 的 JPG、PNG 或 WebP 图片。'
    return
  }
  problem.value = ''
  busy.value = true
  try {
    const decoded = await createImageBitmap(image)
    if (disposed) return decoded.close()
    cancelCrop()
    resetCrop()
    bitmap.value = decoded
  } catch {
    problem.value = '这张图片无法打开，请换一张。'
  } finally {
    busy.value = false
  }
}
const bounds = computed(() => {
  const source = bitmap.value
  if (!source) return { size: 0, width: 0, height: 0 }
  const size = Math.min(source.width, source.height) / zoom.value
  return { size, width: source.width - size, height: source.height - size }
})
watchEffect(() => {
  const canvas = crop.value
  const source = bitmap.value
  if (!canvas || !source) return
  const ctx = canvas.getContext('2d')!
  const { size, width, height } = bounds.value
  ctx.clearRect(0, 0, canvas.width, canvas.height)
  ctx.imageSmoothingQuality = 'high'
  ctx.drawImage(source, width * x.value, height * y.value, size, size, 0, 0, canvas.width, canvas.height)
})
let dragging = false
let origin = { x: 0, y: 0, left: 0, top: 0 }
function beginDrag(event: PointerEvent) {
  if (!event.isPrimary) return
  crop.value?.setPointerCapture(event.pointerId)
  dragging = true
  origin = { x: event.clientX, y: event.clientY, left: x.value, top: y.value }
}
const clamp = (v: number) => Math.max(0, Math.min(1, v))
function drag(event: PointerEvent) {
  if (!dragging || !event.isPrimary || !crop.value) return
  const { width, height, size } = bounds.value
  const unit = size / crop.value.clientWidth
  if (width) x.value = clamp(origin.left - (event.clientX - origin.x) * unit / width)
  if (height) y.value = clamp(origin.top - (event.clientY - origin.y) * unit / height)
}
async function save() {
  busy.value = true
  try {
    const value = crop.value?.toDataURL('image/webp', .9) ?? chosen.value
    await props.commit(value)
  } catch {
    problem.value = '保存失败，请检查浏览器的本地存储权限或剩余空间。'
  } finally {
    busy.value = false
  }
}
</script>
<style scoped>
.portrait-studio { padding: 15px 18px; scrollbar-gutter: stable }
@media (min-height: 570px) {
  .portrait-studio.browsing { display: flex; flex-direction: column; padding-bottom: 0 }
  .browsing .portrait-grid {
    overflow-y: auto;
    overscroll-behavior: contain;
    scrollbar-width: thin;
    scrollbar-color: var(--rule) transparent;
    margin: -5px;
    padding: 5px 5px 10px;
    flex: 1;
    min-height: 0;
    align-content: start;
  }
}
.studio-preview { display: flex; gap: 20px; align-items: center }
.pending-portrait { display: grid; place-items: center; color: var(--sun); background: #ffffff0e; font: var(--type-heading); flex: none }
.style-tags { display: block }
.studio-preview img, .pending-portrait { width: 36%; max-width: 96px; flex: none; aspect-ratio: 1; object-fit: cover; border-radius: 24px; box-shadow: 0 5px 25px #0004 }
.studio-preview h3 { margin: 4px 0; font-family: var(--song); color: var(--sun) }
.portrait-tools { display: flex; gap: 15px; flex-wrap: wrap }
.story-phone .portrait-tools button { font: var(--type-label); color: var(--sun); gap: 4px }
.portrait-themes { display: grid; grid-template-columns: repeat(5,1fr); padding: 3px; margin: 11px 0; background: #ffffff0d; border-radius: 14px }
.story-phone .portrait-themes button { color: var(--muted); min-height: 32px; border-radius: 11px; font: var(--type-label) }
.story-phone .portrait-themes button[aria-pressed=true] { background: var(--sun); color: var(--night); font-weight: var(--font-weight-strong) }
.portrait-grid { display: flex; flex-wrap: wrap; align-items: flex-start; gap: 8px }
.story-phone .portrait-grid button { flex: 0 0 calc(25% - 6px); min-width: 0; aspect-ratio: 1; border-radius: 15px; position: relative; box-shadow: 0 2px 8px #0003 }
.portrait-grid img { display: block; width: 100%; height: 100%; object-fit: cover; border-radius: inherit }
.portrait-grid button[aria-pressed=true] { outline: 2px solid var(--sun); outline-offset: 2px }
.portrait-grid button:hover { box-shadow: 0 0 0 2px var(--rim) }
.portrait-grid span { position: absolute; right: 2px; bottom: 2px; border-radius: 50%; background: var(--sun); color: var(--night); display: grid; padding: 3px }
.portrait-save > div { display: flex; gap: 12px; align-items: center }
.portrait-save button { flex: 1; min-width: 0 }
.crop-tools { display: grid; justify-items: center; gap: 14px }
.crop-tools canvas { width: min(95%, 35dvh); height: auto; border-radius: 18%; outline: 2px solid var(--sun); touch-action: none; cursor: grab; margin-top: 10px }
.crop-tools canvas:active { cursor: grabbing }
.crop-tools label { width: 95%; display: flex; align-items: center; gap: 16px }
.crop-tools input { flex: 1; min-width: 0; accent-color: var(--sun); cursor: pointer }
</style>

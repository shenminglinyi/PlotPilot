<template>
  <Transition name="fog-cross">
    <div :key="image" class="fog-scene" :class="'fog-' + image">
      <img class="fog-image" :src="frameUrl(image)" :alt="descriptions[image]" draggable="false" />
      <template v-if="image === 'title'">
        <div class="fog-sweep" />
        <i class="fog-glow" />
      </template>
    </div>
  </Transition>
  <div class="fog-scene fog-objects" :class="'fog-' + image">
    <canvas
      v-if="!still && ['title', 'lamp', 'rescue', 'loop'].includes(image)"
      ref="rain"
      aria-hidden="true"
    />
    <slot />
  </div>
</template>
<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useMediaQuery } from '@vueuse/core'
import { art, descriptions } from './story'
defineProps<{ image: string; still: boolean }>()
const portrait = useMediaQuery('(max-aspect-ratio: 4/5)')
function frameUrl(id: string) {
  return art(portrait.value && ['room', 'lamp', 'empty'].includes(id) ? id + '-tall' : id)
}
const rain = ref<HTMLCanvasElement>()
onMounted(() => {
  for (const id of ['room', 'radio', 'child', 'letter', 'lamp']) {
    const frame = new Image()
    frame.src = frameUrl(id)
  }
})
watch(rain, (el, _, clean) => {
  const ctx = el?.getContext('2d')
  if (!el || !ctx) return
  const drops = Array.from({ length: 330 }, () => ({
    x: Math.random(),
    y: Math.random(),
    z: Math.random() * 0.8 + 0.2,
  }))
  const resize = new ResizeObserver(() => {
    el.width = el.clientWidth
    el.height = el.clientHeight
  })
  resize.observe(el)
  let frame = 0
  let last = 0
  function draw(now: number) {
    frame = requestAnimationFrame(draw)
    if (now - last < 32 || !ctx || !el) return
    const delta = Math.min(64, now - last)
    last = now
    ctx.clearRect(0, 0, el.width, el.height)
    for (const d of drops) {
      d.y = (d.y + delta * (0.00046 + d.z * 0.00063)) % 1
      d.x = (d.x + 1 - delta * 0.000052 * d.z) % 1
      const x = d.x * el.width
      const y = d.y * el.height
      ctx.strokeStyle = 'rgba(199,230,242,' + 0.17 * d.z + ')'
      ctx.beginPath()
      ctx.moveTo(x, y)
      ctx.lineTo(x - 2 * d.z, y + 21 * d.z)
      ctx.stroke()
    }
  }
  frame = requestAnimationFrame(draw)
  clean(() => {
    resize.disconnect()
    cancelAnimationFrame(frame)
  })
})
</script>

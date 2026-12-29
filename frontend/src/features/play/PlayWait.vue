<template>
  <div class="story-wait">
    <component
      :is="still ? 'div' : 'button'"
      class="paper-stage"
      :type="still ? undefined : 'button'"
      :aria-label="still ? undefined : '放飞纸鹤'"
      :title="still ? undefined : '轻点书页，放飞纸鹤'"
      @click="!still && flight++"
    >
      <svg viewBox="0 0 320 98" aria-hidden="true">
        <defs>
          <radialGradient :id="id + '-light'">
            <stop stop-color="var(--sun)" stop-opacity=".45" />
            <stop offset=".4" stop-color="var(--rim)" stop-opacity=".13" />
            <stop offset="1" stop-color="var(--rim)" stop-opacity="0" />
          </radialGradient>
          <linearGradient :id="id + '-paper'" x2="0" y2="1">
            <stop stop-color="var(--sun)" />
            <stop offset="1" stop-color="var(--rim)" stop-opacity=".38" />
          </linearGradient>
          <g :id="id + '-leaf'">
            <path d="M0 10Q14 2 32 6L29-11Q11-14 0-4Z" :fill="'url(#' + id + '-paper)'" />
            <path d="M0 10Q14 2 32 6L29-11Q11-14 0-4Z" fill="none" stroke="var(--sun)" />
          </g>
        </defs>

        <g transform="translate(160 76)">
          <ellipse class="breath" cy="-7" rx="92" ry="45" :fill="'url(#' + id + '-light)'" />
          <g v-for="side in [-1, 1]" :key="side" :transform="'scale(' + side + ' 1)'">
            <g fill="none" stroke="currentColor">
              <path d="M44 8H91M103 8H141" opacity=".26" />
              <path d="M14-8C46-66 85 3 140-51" opacity=".22" stroke-dasharray="1 5" stroke-linecap="round" />
              <path d="M0 13Q15 7 36 9L33-7M0 15Q17 10 39 12" opacity=".8" />
            </g>
            <path d="M97 5L100 8 97 11 94 8Z" fill="currentColor" />
            <path
              v-for="(point, i) in sparks"
              :key="i"
              class="spark"
              d="M0-4Q0 0 3 0Q0 0 0 4Q0 0-3 0Q0 0 0-4"
              fill="var(--sun)"
              :transform="'translate(' + point + ')'"
              :style="{ animationDelay: i * -0.7 + side * 0.4 + 's' }"
            />
            <use :href="'#' + id + '-leaf'" />
          </g>

          <g v-for="i in 2" :key="i" class="leaf" :style="{ animationDelay: (i - 1) * 0.32 + 's' }">
            <use :href="'#' + id + '-leaf'" />
          </g>
          <path d="M0-3V11" stroke="var(--night)" opacity=".38" />

          <g v-for="group in flight ? [0, flight] : [0]" :key="group">
            <g v-for="i in group ? 3 : 2" :key="i" :transform="(i + group) % 2 ? '' : 'scale(-1 1)'">
              <g
                class="crane"
                :class="{ flock: group }"
                :style="{
                  animationDelay: (group ? (i - 1) * 0.16 : -i * 2.1) + 's',
                  '--reach': i === 3 ? '60px' : '138px',
                }"
                @animationend.self="group && i === 3 && flight === group && (flight = 0)"
              >
                <path class="wing far" fill="var(--rim)" d="M-4 1L-3-14 5-2 3 2Z" />
                <path fill="var(--sun)" d="M-16-4L3 0 11-9 15-5 11-6 5 2-1 4Z" />
                <path fill="var(--rim)" d="M-9-2L2 1-1 4Z" />
                <path class="wing" fill="var(--sun)" d="M-4 1L-13-13 3-5 3 1Z" />
                <path class="wing" fill="var(--rim)" d="M-13-13L3-5 3 1Z" opacity=".54" />
              </g>
            </g>
          </g>
        </g>
      </svg>
    </component>
    <div class="wait-caption">
      <span role="status">{{ message }}</span>
      <button v-if="cancellable" type="button" @click="emit('cancel')">停止等待</button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, useId } from 'vue'
import { usePreferredReducedMotion } from '@vueuse/core'

const props = withDefaults(
  defineProps<{
    phase: 'opening' | 'turn' | 'sequel'
    writing: boolean
    delayed: boolean
    cancellable?: boolean
  }>(),
  { cancellable: true },
)
const emit = defineEmits<{ cancel: [] }>()
const id = useId()
const motion = usePreferredReducedMotion()
const still = computed(() => motion.value === 'reduce')
const flight = ref(0)
const sparks = ['19 -35', '49 -17', '75 -37', '103 -12', '132 -27']
const message = computed(() => {
  if (props.delayed) return '仍在等待模型回应'
  if (props.writing) return props.phase === 'opening' ? '正在写下序幕' : '正在续写'
  return { opening: '序幕将启', turn: '正在演绎', sequel: '下一幕将启' }[props.phase]
})
</script>

<style scoped>
.story-wait {
  display: grid;
  justify-items: center;
  color: var(--sun);
}
.story-wait .paper-stage {
  display: block;
  color: var(--rim);
  width: min(100%, 318px);
  background: none;
  border: none;
  border-radius: 10px;
  padding: 0;
}
.paper-stage svg {
  width: 100%;
  display: block;
  overflow: visible;
  pointer-events: none;
}
.wait-caption {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  align-items: center;
  width: 100%;
  text-align: right;
  column-gap: 14px;
  font: var(--type-label);
  letter-spacing: var(--tracking-wide);
}
.wait-caption span:only-child {
  grid-column: 1 / -1;
  text-align: center;
}
.wait-caption button {
  justify-self: start;
  color: var(--muted);
}
.wait-caption button::before {
  content: '';
  width: 1px;
  height: 12px;
  margin-right: 6px;
  background: var(--rule);
}
.wait-caption button:hover {
  color: var(--sun);
}
.spark {
  opacity: 0.6;
}
.crane {
  transform: translate(66px, -40px) scale(0.72);
}
.far {
  opacity: 0.7;
}
@media (max-height: 720px), (max-width: 600px) {
  .story-wait .paper-stage {
    width: min(100%, 242px);
  }
}
@media (prefers-reduced-motion: no-preference) {
  .leaf {
    animation: turn-leaf 2.5s ease-in-out infinite;
  }
  .crane {
    animation: glide 4.2s linear infinite;
  }
  .crane.flock {
    animation: soar 1.9s ease-out both;
  }
  .wing {
    animation: beat 0.85s ease-in-out infinite alternate;
  }
  .far {
    animation-delay: -0.12s;
  }
  .spark {
    animation: twinkle 2.45s ease-in-out infinite alternate;
  }
  .breath {
    animation: kindle 2.5s ease-in-out infinite;
    transition: transform 0.28s ease;
  }
  .paper-stage:hover .breath {
    transform: scale(1.16);
  }
}
@keyframes turn-leaf {
  0%,
  15% {
    transform: scaleX(1) skewY(0deg);
  }
  40% {
    transform: scaleX(0.05) skewY(-33deg);
  }
  65%,
  100% {
    transform: scaleX(-1) skewY(0deg);
  }
}
@keyframes glide {
  0% {
    opacity: 0;
    transform: translate(0, -6px) rotate(-46deg) scale(0.1);
  }
  16% {
    opacity: 1;
    transform: translate(26px, -30px) rotate(-22deg) scale(0.68);
  }
  37% {
    transform: translate(59px, -40px) rotate(7deg) scale(0.88);
  }
  62% {
    opacity: 0.95;
    transform: translate(97px, -34px) rotate(-4deg) scale(0.78);
  }
  86%,
  100% {
    opacity: 0;
    transform: translate(152px, -65px) rotate(-25deg) scale(0.34);
  }
}
@keyframes beat {
  0%,
  10% {
    transform: scaleY(1);
  }
  82%,
  100% {
    transform: scaleY(-0.54);
  }
}
@keyframes soar {
  0% {
    transform: translateY(-8px) scale(0.15);
    opacity: 0;
  }
  28% {
    transform: translate(25px, -52px) rotate(-28deg) scale(1.15);
    opacity: 1;
  }
  68% {
    opacity: 0.85;
  }
  100% {
    transform: translate(var(--reach), var(--flight-height, -68px)) rotate(-40deg) scale(0.42);
    opacity: 0;
  }
}
@keyframes twinkle {
  from {
    opacity: 0.12;
  }
  to {
    opacity: 1;
  }
}
@keyframes kindle {
  0%,
  100% {
    opacity: 0.5;
  }
  40% {
    opacity: 1;
  }
}
</style>

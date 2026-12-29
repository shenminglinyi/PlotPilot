<template>
  <div class="play-sky" aria-hidden="true">
    <svg viewBox="0 0 1600 360" preserveAspectRatio="xMidYMid slice">
      <defs>
        <linearGradient id="pp-dusk" x2="0" y2="1">
          <stop stop-color="var(--night)" />
          <stop offset=".38" stop-color="var(--sky)" />
          <stop offset=".65" stop-color="var(--haze)" />
          <stop offset="1" stop-color="var(--night)" />
        </linearGradient>
        <radialGradient id="pp-light">
          <stop stop-color="var(--sun)" stop-opacity=".88" />
          <stop offset=".38" stop-color="var(--rim)" stop-opacity=".38" />
          <stop offset="1" stop-color="var(--rim)" stop-opacity="0" />
        </radialGradient>
        <radialGradient id="pp-planet" cx=".24" cy=".16" r=".81">
          <stop stop-color="#f0e4d4" />
          <stop offset=".17" stop-color="#c8aad2" />
          <stop offset=".45" stop-color="#615e91" />
          <stop offset=".73" stop-color="#1a2046" />
          <stop offset="1" stop-color="#090d26" />
        </radialGradient>
        <linearGradient id="pp-fade" x2="0" y2="1">
          <stop stop-color="var(--night)" stop-opacity="0" />
          <stop offset=".53" stop-color="var(--night)" stop-opacity=".8" />
          <stop offset="1" stop-color="var(--night)" />
        </linearGradient>
        <linearGradient id="pp-mist">
          <stop stop-color="var(--sun)" stop-opacity="0" />
          <stop offset=".5" stop-color="var(--sun)" stop-opacity=".28" />
          <stop offset="1" stop-color="var(--sun)" stop-opacity="0" />
        </linearGradient>
        <pattern id="pp-windows" width="11" height="18" patternUnits="userSpaceOnUse">
          <path d="M2 3h3m-2 7h1m4 4h2" stroke="var(--sun)" stroke-width="2" opacity=".5" />
        </pattern>
        <g id="pp-pine" fill="var(--night)">
          <path
            d="M0 0l-8 22 5-2-11 14 9-2-13 16 12-4-17 20 20-5-1 20h7L2 59l18 6-15-20 13 4-12-16 9 2-12-16 6 3Z"
          />
        </g>
        <g id="pp-roof">
          <path
            fill="var(--night)"
            d="M-26 3q14 0 24-8l2-4 2 4Q13 2 26 3l5-3q-2 5-13 6v9h-36V6Q-29 4-31 0Z"
          />
          <path d="M-12 7v5m6-5v5m6-5v5m6-5v5m6-5v5" stroke-width="2.3" stroke="var(--sun)" />
        </g>
      </defs>
      <path fill="url(#pp-dusk)" d="M0 0h1600v360H0z" />
      <g fill="var(--sun)">
        <circle v-for="s in stars" :key="s.x" :cx="s.x" :cy="s.y" :r="s.size" :opacity="s.opacity" />
      </g>
      <ellipse cx="800" cy="166" rx="530" ry="205" fill="url(#pp-light)" opacity=".68" />
      <g v-if="vista === 'orbit'">
        <ellipse cx="799" cy="135" rx="180" ry="121" fill="url(#pp-light)" />
        <circle cx="800" cy="132" r="61" fill="url(#pp-planet)" />
        <g transform="rotate(-16 800 132)" stroke="var(--sun)" fill="none">
          <path d="M740 121C502 117 553 157 805 153S1072 118 860 121" stroke-width="3" opacity=".43" />
          <path d="M740 119C465 108 517 163 805 158S1105 111 860 120" opacity=".36" />
        </g>
        <path d="M0 303Q915 8 1600 312L1600 360H0" fill="var(--night)" stroke="var(--rim)" stroke-width="2" />
        <path d="M0 303Q915 0 1600 312" fill="none" stroke="var(--rim)" opacity=".4" />
        <circle cx="652" cy="93" r="10" fill="url(#pp-planet)" />
        <path d="M967 92l145-61-142 63Z" fill="url(#pp-mist)" />
      </g>
      <g v-else>
        <circle cx="800" cy="134" r="110" fill="url(#pp-light)" opacity=".54" />
        <circle cx="800" cy="134" :r="vista === 'tide' ? 50 : 35" fill="var(--sun)" />
        <path
          v-for="i in 9"
          :key="i"
          :d="'M' + (240 + noise(i) * 880) + ' ' + (96 + noise(i + 80) * 98) + 'q110 -8 370 -1q-180 7-370 1'"
          fill="url(#pp-mist)"
        />
        <path v-for="(path, i) in ridges" :key="i" :d="path" fill="var(--night)" :opacity="0.21 + i * 0.19" />
        <g v-if="vista === 'city'">
          <g
            v-for="b in towers"
            :key="b.x"
            :transform="'translate(' + b.x + ' ' + b.y + ')'"
            :opacity="b.opacity"
          >
            <path d="M2 6h7V2h4v-13h1V2h8v4h5v120H2Z" fill="var(--night)" />
            <path d="M4 9h19v90H4z" fill="url(#pp-windows)" />
          </g>
        </g>
        <path d="M0 220H1600V360H0Z" fill="url(#pp-dusk)" opacity=".46" />
        <path
          v-for="r in reflections"
          :key="r.y"
          :d="'M' + r.x + ' ' + r.y + 'h' + r.width"
          stroke="var(--sun)"
          :opacity="r.opacity"
        />
        <g v-if="vista === 'ink'">
          <path
            d="M900 223Q960 205 1000 204L1042 188 1089 197 1200 148 1246 175 1400 158 1600 60V330H902Z"
            fill="var(--night)"
            opacity=".88"
          />
          <g transform="translate(1038,129)">
            <path d="M0-20v30" stroke="var(--night)" stroke-width="2" />
            <use
              v-for="i in 5"
              :key="i"
              href="#pp-roof"
              :transform="'translate(0 ' + (i - 1) * 14 + ') scale(' + (0.46 + i * 0.13) + ',1.12)'"
            />
          </g>
          <use href="#pp-roof" transform="translate(987 189) scale(.98)" />
          <use href="#pp-roof" transform="translate(1100 172) scale(1.37)" />
          <g v-for="p in pines" :key="p.x">
            <use href="#pp-pine" :transform="'translate(' + p.x + ' ' + p.y + ') scale(' + p.size + ')'" />
          </g>
          <path d="M0 100Q232 150 425 178L574 210 720 246 0 326Z" fill="var(--night)" />
          <path d="M572 220 Q687 166 767 226L764 232Q685 187 606 233Z" fill="var(--night)" />
          <path
            d="M600 200 Q690 165 762 217 M620 195v12m18-18v13m19-16v12m20-13v13m19-11v13m18-8v11m18-4v11m16-3v11"
            fill="none"
            stroke="var(--night)"
            stroke-width="1.8"
          />
          <path d="M702 187l4-18h4l6 22-8-2-1 6-3-1v-6zM697 169l11-5 11 6z" fill="var(--night)" />
          <circle cx="719" cy="180" r="16" fill="url(#pp-light)" />
          <path d="M716 177h6v7h-6z" fill="var(--sun)" />
        </g>
        <g v-else-if="vista === 'tide'" fill="var(--night)">
          <path d="M672 226h72l-9 6h-53zm34-61v58h-30q16-20 30-58m4 10 21 46h-21z" />
          <path d="M859 138q6-2 11 3 2-7 11-7-7 2-10 10zm37-12 6 2 7-6-6 9zm-10 24 7 3 7-4-7 7z" />
        </g>
        <path
          d="M0 221Q550 208 815 220T1600 223Q1100 225 811 224T0 221Z"
          opacity=".22"
          fill="url(#pp-mist)"
        />
      </g>
      <path d="M0 202h1600v158H0z" fill="url(#pp-fade)" />
    </svg>
    <div v-if="weather && weather !== 'still'" class="sky-drift" :class="weather">
      <i
        v-for="i in 49"
        :key="i"
        :style="{
          left: noise(i) * 100 + '%',
          animationDelay: -noise(i + 15) * 12 + 's',
          opacity: 0.12 + noise(i + 23) * 0.5,
        }"
      />
    </div>
  </div>
</template>

<script setup lang="ts">
import type { Scene, Vista } from './api'

defineProps<{ vista: Vista; weather?: Scene['weather'] }>()
// Stable silhouettes across turns and when rewinding. No network artwork.
function noise(i: number) {
  const n = Math.sin(i * 117.7) * 4313.1
  return n - Math.floor(n)
}
const stars = Array.from({ length: 225 }, (_, i) => ({
  x: noise(i) * 1600,
  y: noise(i + 88) * 197,
  size: 0.3 + noise(i + 4) ** 5 * 1.4,
  opacity: 0.3 + noise(i + 5) * 0.64,
}))
const ridges = Array.from({ length: 4 }, (_, i) => {
  let h = 0
  return (
    Array.from({ length: 401 }, (_, j) => {
      const x = j * 4
      h = h * 0.9 + (noise(j + 400 * i) - 0.5) * 7
      const y =
        149 +
        i * 21 +
        15 * Math.cos(x * 0.025 + i * 8) +
        11 * Math.cos(x * 0.042 + i * 5) +
        h +
        30 * Math.cos((x - 800) * 0.008) -
        Math.abs(x - 800) * 0.085
      return (j ? 'L' : 'M') + x + ' ' + Math.round(y)
    }).join('') + 'V280H0Z'
  )
})
const pines = Array.from({ length: 96 }, (_, i) => {
  const x = 690 * noise(i)
  const size = (0.25 + noise(i + 40)) * (1 - x / 790)
  return { x, y: 92 + x * 0.22 - 65 * size, size }
})
const reflections = Array.from({ length: 90 }, (_, i) => ({
  x: 795 + (noise(i) - 0.55) * (20 + i * 1.8),
  y: 220 + i * 0.93,
  width: 4 + noise(i + 2) * 32,
  opacity: noise(i + 9) * 0.56,
}))
const towers = Array.from({ length: 65 }, (_, i) => ({
  x: i * 25,
  y: 170 + 50 * noise(i) - Math.abs(i - 32) * 3.8,
  opacity: 0.5 + 0.45 * noise(i + 9),
}))
</script>

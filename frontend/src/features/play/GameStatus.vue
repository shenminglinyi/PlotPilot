<template>
  <aside class="game-status" aria-label="本局局势">
    <div class="game-role">
      <small>{{
        scene.ending ? '终幕 · 已行动 ' + scene.turn + ' 次' : '第 ' + (scene.turn + 1) + ' 回'
      }}</small>
      <h2>{{ source.role }}</h2>
      <p v-if="board.meters.length || !scene.turn">{{ source.goal }}</p>
      <details v-if="board.background" class="role-history" :open="!scene.turn">
        <summary>故事缘起</summary>
        <p>{{ board.background }}</p>
      </details>
    </div>
    <div v-if="board.meters.length" class="game-meters">
      <div v-for="(m, i) in board.meters" :key="m.name" class="game-meter">
        <div class="game-row">
          <component :is="[Target, Shield, Sparkles][i]" />
          <span>{{ m.name }}</span>
          <small v-if="m.change" :class="m.change > 0 ? 'gain' : 'cost'">{{ signed(m.change) }}</small>
          <strong>{{ m.value }}</strong>
        </div>
        <div class="meter-track" aria-hidden="true">
          <i :style="{ width: m.value + '%' }" />
          <b :style="{ left: m.at + '%' }" />
        </div>
        <small v-if="i === 2 && board.unlocked">
          {{ board.used ? '已使用' : '可用' }} · {{ board.opportunity }}
        </small>
        <small v-else
          >{{ i === 1 ? '降至' : '升至' }} {{ m.at }} {{ m.rule
          }}{{ i === 2 ? ' · ' + board.opportunity : '' }}</small
        >
      </div>
    </div>
    <details class="game-cast" :open="wide">
      <summary>人物关系 <ChevronDown /></summary>
      <small v-if="!scene.ending && !board.meters.length && board.contacts.length > 1" class="cast-hint">
        点名字对话，可同时选两人
      </small>
      <div v-for="c in board.contacts" :key="c.name" class="game-row">
        <span v-if="scene.ending">{{ c.name }}</span>
        <button
          v-else
          type="button"
          :disabled="busy || (targets.length === 2 && !targets.includes(c.name))"
          :aria-pressed="targets.includes(c.name)"
          :aria-label="'对' + c.name + '说话'"
          :title="'对' + c.name + '说话'"
          @click="emit('talk', c.name)"
        >
          {{ c.name }} <Quote />
        </button>
        <small v-if="c.change" :class="c.change > 0 ? 'gain' : 'cost'">{{ signed(c.change) }}</small>
        <small v-if="c.relation">{{ c.relation }}</small>
        <small v-else>{{ c.attitude }} · {{ c.trust }}</small>
      </div>
    </details>
  </aside>
</template>

<script setup lang="ts">
import { useMediaQuery } from '@vueuse/core'
import { Sparkles, Shield, Target, ChevronDown, Quote } from '@/components/icons'
import { signed, type Run, type GameBoard } from './api'
defineProps<{ scene: Run['scene']; source: Run['source']; board: GameBoard; busy: boolean; targets: string[] }>()
const emit = defineEmits<{ talk: [name: string] }>()
const wide = useMediaQuery('(min-width: 960px)')
</script>

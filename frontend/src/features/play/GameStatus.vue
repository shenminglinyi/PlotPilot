<template>
  <aside class="game-status" aria-label="本局局势">
    <div class="game-role">
      <small>{{
        scene.ending ? '终幕 · 已行动 ' + scene.turn + ' 次' : '第 ' + (scene.turn + 1) + ' 回'
      }}</small>
      <button v-if="scene.journey" type="button" class="role-portrait" :disabled="busy" aria-label="查看我的角色面板"
        @click="emit('phone', '', 'roles')">
        <CastPortrait name="" />
        <span>{{ source.player?.name || source.role }}<small v-if="source.player?.name">{{ source.role }}</small></span>
      </button>
      <h2 v-else>{{ source.role }}</h2>
      <p v-if="!scene.journey">{{ source.goal }}</p>
      <details v-if="board.background" class="role-history" :open="!scene.turn && !scene.journey">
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
    <CastLedger
      v-if="scene.journey"
      :journey="scene.journey"
      :scene="scene"
      :busy="busy"
      :targets="targets"
      @talk="emit('talk', $event)"
      @phone="(name, view) => emit('phone', name, view)"
    />
    <div v-else class="game-cast">
      <div v-for="c in board.contacts" :key="c.name" class="game-row">
        <button :disabled="busy || !!scene.ending" @click="emit('talk', c.name)">{{ c.name }}</button>
        <small>{{ c.relation || c.attitude }}</small>
      </div>
    </div>
  </aside>
</template>

<script setup lang="ts">
import CastPortrait from './CastPortrait.vue'
import CastLedger from './CastLedger.vue'
import { Sparkles, Shield, Target } from '@/components/icons'
import { signed, type Run, type GameBoard } from './api'
defineProps<{ scene: Run['scene']; source: Run['source']; board: GameBoard; busy: boolean; targets: string[] }>()
const emit = defineEmits<{ talk: [name: string]; phone: [name: string, view: 'profile' | 'chat' | 'roles'] }>()
</script>

<style scoped>
.role-portrait small { display: block; margin-top: 3px }
</style>

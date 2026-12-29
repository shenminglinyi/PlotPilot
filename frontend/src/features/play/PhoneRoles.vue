<template>
  <div class="phone-body phone-roles">
    <section class="player-pass">
      <div class="pocket-title">
        <button class="edit-portrait" aria-label="更换我的头像" @click="emit('portrait')">
          <CastPortrait name="" /><span>换头像</span>
        </button>
        <div class="grow">
          <small>{{ moment({ act: run.source.act ?? 1, turn: run.scene.turn }) }}</small>
          <strong>{{ run.source.player?.name || run.source.role }}</strong>
          <small v-if="summary">{{ summary }}</small>
          <button class="edit-identity" @click="emit('edit')"><Pencil /> 编辑人设</button>
        </div>
      </div>
      <p v-if="run.source.player?.traits" class="player-traits">{{ run.source.player.traits }}</p>
      <details v-if="run.source.player?.background" class="player-bio">
        <summary>个人经历</summary>
        <p>{{ run.source.player.background }}</p>
      </details>
      <small><MapPin /> {{ run.scene.location }} · {{ run.scene.time }}</small>
      <div class="player-counts">
        <button aria-label="查看随身道具" @click="emit('bag')"><b>{{ held }}</b> 道具 <ChevronRight /></button>
        <span><b>{{ completed }} / {{ journey.tasks.length }}</b>任务</span>
        <span><b>{{ earned }} / {{ journey.badges.length }}</b>成就</span>
      </div>
    </section>
    <section class="phone-stats">
      <h3>我的属性 <small>满值 100</small></h3>
      <details v-for="stat in stats" :key="stat.name">
        <summary>
          <span>{{ stat.name }}</span>
          <span class="bond-track"><i :style="{ width: stat.value + '%' }" /></span>
          <b>{{ stat.value }}</b>
          <small :class="{ gain: (stat.change ?? 0) > 0, cost: (stat.change ?? 0) < 0 }">{{ stat.change ? signed(stat.change) : '' }}</small>
          <ChevronDown />
        </summary>
        <p>{{ stat.description }}</p>
        <p v-if="stat.reason"><small>最近变化 · {{ stat.when }}</small><br />{{ stat.reason }}</p>
      </details>
    </section>
    <section v-if="run.scene.board?.meters.length" class="phone-stats">
      <h3>本幕局势</h3>
      <div class="role-meter" v-for="meter in run.scene.board.meters" :key="meter.name">
        <span>{{ meter.name }}</span>
        <b>{{ meter.value }}</b>
        <small>{{ meter.rule }} {{ meter.at }}</small>
      </div>
    </section>
    <section class="role-goal" v-if="goal">
      <h3>本幕目标 <small>{{ taskState(goal, !!run.scene.ending) }}</small></h3>
      <p>{{ goal.title }}</p>
      <small v-if="goal.evidence || goal.condition">{{ goal.evidence || goal.condition }}</small>
    </section>
    <section class="phone-cast">
      <h3>人物关系 <small>{{ journey.people.length }} 人</small></h3>
      <small v-if="!journey.people.length">结识新人物后，在这里查看对方的动机与经历。</small>
      <button v-for="person in journey.people" :key="person.name" :aria-label="'查看' + person.name + '的角色面板'"
        @click="emit('profile', person.name)">
        <CastPortrait :name="person.name" :here="person.present" />
        <span class="grow"><strong>{{ person.name }}</strong><small>{{ person.relation }}</small></span>
        <span class="role-trust">{{ person.attitude }}<small>信任 {{ person.trust }}</small></span>
        <ChevronRight />
      </button>
    </section>
  </div>
</template>
<script setup lang="ts">
import { computed } from 'vue'
import { ChevronDown, ChevronRight, MapPin, Pencil } from '@/components/icons'
import { signed, type Journey, type Run } from './api'
import { moment, taskState } from './journey'
import CastPortrait from './CastPortrait.vue'

const props = defineProps<{ run: Run; journey: Journey }>()
const emit = defineEmits<{ profile: [name: string]; bag: []; portrait: []; edit: [] }>()
const summary = computed(() => {
  const { role, player } = props.run.source
  return [player?.name && role, player?.gender, player?.age].filter(Boolean).join(' · ')
})
const held = computed(() => props.journey.inventory?.filter(item => item.held).length ?? 0)
const completed = computed(() => props.journey.tasks.filter(q => q.state === 'done').length)
const earned = computed(() => props.journey.badges.filter(b => b.earned).length)
const goal = computed(() => props.journey.tasks.find(q => q.id === 'main'))
const descriptions: Record<string, string> = {
  精力: '影响体力消耗与恢复。劳累会消耗精力，休整可以恢复。',
  专注: '影响观察细节和完成精细操作的能力。',
  胆识: '影响冒险、交涉和承受压力的表现。',
}
const stats = computed(() => {
  const attributes = (props.journey.attributes ?? []).map(s => ({
    ...s, description: descriptions[s.name],
    when: s.act ? moment({ act: s.act, turn: s.turn ?? 0 }) : '',
  }))
  const cast = props.journey.people
  if (cast.length) {
    attributes.push({
      name: '人缘', value: Math.round(cast.reduce((sum, p) => sum + p.trust, 0) / cast.length),
      description: '所有已结识角色对你的平均信任值，随交谈、赠礼和行动变化。', when: '',
    })
  }
  return attributes
})
</script>

<style scoped>
.player-pass .edit-identity { justify-self: start; font: var(--type-label); color: var(--sun); gap: 5px; min-height: 30px }
.player-pass .player-traits, .player-bio { margin-top: 14px; line-height: var(--line-height-body); white-space: pre-line }
.player-bio summary { cursor: pointer; color: var(--sun) }
.player-bio p { margin-top: 8px; color: var(--muted) }
</style>

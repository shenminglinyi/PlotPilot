<template>
  <aside class="journey-column" aria-label="任务与成就">
    <details v-if="main" class="quest-sheet" :open="wide">
      <summary>
        <span class="quest-label">
          <Compass /> 本幕目标
          <small v-if="side.length" class="quest-count">支线 {{ completed }} / {{ side.length }}</small>
          <ChevronDown class="fold-arrow" />
        </span>
        <strong>{{ main.title }}</strong>
        <small :class="{ gain: main.state === 'done', cost: main.state === 'failed' }">
          {{ taskState(main, ended) }}
        </small>
      </summary>
      <div v-if="main.condition || main.stakes || main.evidence" class="quest-detail">
        <p v-if="main.condition">{{ main.condition }}</p>
        <p v-if="main.stakes && main.state === 'active'">利害 · {{ main.stakes }}</p>
        <p v-if="main.evidence" class="proof">{{ main.evidence }}</p>
      </div>
      <div v-if="side.length" class="side-tasks">
        <div class="quest-label"><Flag /> 支线任务 <small>{{ completed }} / {{ side.length }}</small></div>
        <details v-for="task in side" :key="task.id" class="side-task" :open="task.state === 'active'">
          <summary>
            <strong>{{ task.title }}</strong>
            <small :class="{ gain: task.state === 'done', cost: task.state === 'failed' }">
              {{ taskState(task, ended) }}
            </small>
          </summary>
          <div class="quest-detail">
            <small v-if="task.owner">{{ task.owner }}</small>
            <small v-if="task.due && !ended && task.state === 'active'" class="cost">
              剩 {{ task.due - scene.turn }} 次行动
            </small>
            <p>{{ task.condition }}</p>
            <p v-if="task.stakes">利害 · {{ task.stakes }}</p>
            <p v-if="task.evidence" class="proof">{{ task.evidence }}</p>
            <button
              v-if="!ended && task.state === 'active' && task.owner && here.has(task.owner)"
              :disabled="busy"
              @click="emit('suggest', task.owner, task.kind === 'talk' ? '你接下来有什么打算？' : '关于「' + task.title + '」，')"
            >
              找{{ task.owner }}谈谈 <ArrowRight />
            </button>
          </div>
        </details>
      </div>
      <button v-if="scene.clues.length" class="quest-clue" @click="emit('notes')" :disabled="busy">
        <Search />
        <span>线索 · {{ scene.clues[scene.clues.length - 1].title }}</span>
        <ChevronRight />
      </button>
    </details>

    <section v-if="journey.leads?.length" class="phone-leads">
      <div class="quest-label"><PhoneIcon /> 私聊动向</div>
      <button v-for="lead in journey.leads" :key="lead.id" :disabled="busy" @click="emit('follow', lead)">
        <span><strong>{{ lead.name }} · {{ lead.kind }}</strong>{{ lead.impact }}</span>
        <small>{{ ended ? '续演跟进' : '跟进主线' }} <ArrowRight /></small>
      </button>
    </section>
    <div class="awards">
      <button class="quest-label" @click="show = true">
        <Star /> 成就册 <small>{{ earned }} / {{ journey.badges.length }}</small><ChevronRight />
      </button>
      <button class="medal-case" aria-label="查看全部成就与解锁条件" @click="show = true">
        <span v-for="b in journey.badges" :key="b.id" :title="b.condition" :class="{ unlocked: b.earned }">
          <StoryMedal :badge="b" />
          <span>{{ b.title }}</span>
        </span>
      </button>
    </div>

    <PlayDialog v-if="show" class="play-modal" :title="'成就册 · ' + earned + ' / ' + journey.badges.length" @close="show = false">
      <small>记录这条路线上的经历。续演保留已解锁成就，回溯会回到当时的记录。</small>
      <div v-for="b in journey.badges" :key="b.id" class="badge-row">
        <StoryMedal :badge="b" />
        <div class="grow"><strong>{{ b.title }}</strong><small>{{ b.condition }}</small></div>
        <small v-if="b.earned" class="unlocked">{{ moment(b.earned) }}</small>
        <small v-else><Padlock /> {{ b.progress }} / {{ b.target }}</small>
      </div>
    </PlayDialog>
  </aside>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useMediaQuery } from '@vueuse/core'
import { Compass, Flag, Star, ArrowRight, Padlock, ChevronRight, ChevronDown, Search } from '@/components/icons'
import PlayDialog from './PlayDialog.vue'
import StoryMedal from './StoryMedal.vue'
import PhoneIcon from './PhoneIcon.vue'
import type { Journey, Scene, PhoneLead } from './api'
import { moment, taskState } from './journey'

const props = defineProps<{ journey: Journey; scene: Scene; busy: boolean }>()
const emit = defineEmits<{ suggest: [name: string, draft: string]; notes: []; follow: [lead: PhoneLead] }>()
const show = ref(false)
const wide = useMediaQuery('(min-width: 960px)')
const ended = computed(() => !!props.scene.ending)
const here = computed(() => new Set(props.scene.people.map(p => p.name)))
const main = computed(() => props.journey.tasks.find(q => q.id === 'main'))
const side = computed(() => props.journey.tasks.filter(q => q.id !== 'main'))
const completed = computed(() => side.value.filter(q => q.state === 'done').length)
const earned = computed(() => props.journey.badges.filter(b => b.earned).length)
</script>

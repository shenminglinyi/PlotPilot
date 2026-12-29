<template>
  <nav class="pocket-tabs" aria-label="道具分类">
    <button v-for="tab in tabs" :key="tab.name" :aria-pressed="page === tab.name" @click="page = tab.name">
      {{ tab.name }} {{ tab.count }}
    </button>
  </nav>
  <div :key="page" class="phone-body pocket-list">
    <template v-if="page === '随身'">
      <div v-if="!held.length" class="pocket-empty">
        <Box :size="34" />
        <strong>背包还是空的</strong>
        <small>剧情中获得的物品和角色送来的礼物会放在这里。</small>
        <button v-if="!contact" @click="emit('action', '我仔细查看随身物品和周围，寻找能派上用场的道具。')">
          {{ scene.ending ? '续演寻找道具' : '寻找道具' }} <ArrowRight />
        </button>
      </div>
      <div v-for="item in held" :key="item.name" class="pocket-entry">
        <div class="pocket-title">
          <span class="pocket-symbol"><component :is="icons[item.kind]" :size="23" /></span>
          <div class="grow">
            <strong>{{ item.name }}</strong>
            <small>{{ item.kind }} · {{ itemAction(last(item)) }} · {{ last(item).location }}</small>
          </div>
        </div>
        <p>{{ last(item).quote }}</p>
        <div class="pocket-actions">
          <button v-if="!contact" :aria-label="'使用' + item.name" @click="emit('action', '我尝试使用「' + item.name + '」推进当前目标。')">
            {{ scene.ending ? '续演使用' : '使用' }}
          </button>
          <button :aria-label="'询问' + item.name" @click="emit('ask', '我手里有「' + item.name + '」，你知道它有什么用吗？')">询问</button>
          <button class="pocket-send" :aria-label="'赠送' + item.name" @click="emit('gift', item.name)">
            <GiftIcon /> {{ contact ? '送给' + contact : '赠送' }}
          </button>
        </div>
      </div>
    </template>
    <template v-else-if="page === '线索'">
      <p v-if="!scene.clues.length" class="pocket-empty">调查场景后，发现的线索会记在这里。</p>
      <div v-for="clue in [...scene.clues].reverse()" :key="clue.title" class="pocket-entry">
        <div class="pocket-title"><Search /><strong class="grow">{{ clue.title }}</strong><small>{{ clue.who }}</small></div>
        <p>{{ clue.detail }}</p>
        <div class="pocket-actions">
          <button @click="emit('ask', '关于「' + clue.title + '」，你知道些什么？')">询问</button>
          <button v-if="!contact" @click="emit('action', '我去调查「' + clue.title + '」这条线索。')">
            {{ scene.ending ? '续演调查' : '调查' }} <ArrowRight />
          </button>
        </div>
      </div>
    </template>
    <template v-else>
      <p v-if="!history.length" class="pocket-empty">获得、使用和转交道具后，记录会保存在这里。</p>
      <div v-for="(entry, index) in history" :key="index" class="pocket-entry pocket-record">
        <small>{{ moment(entry) }} · {{ entry.location }}</small>
        <strong>{{ entry.name }} · {{ itemAction(entry) }}</strong>
        <p>{{ entry.quote }}</p>
      </div>
    </template>
  </div>
  <small v-if="page !== '记录'" class="phone-footnote">
    {{ contact ? '选择后回到私聊，确认后才会送出。' : '赠送不占行动次数，对方收下才会转移。' }}
  </small>
</template>
<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowRight, Box, Briefcase, Document, Flame, Search, Star } from '@/components/icons'
import { itemAction, moment } from './journey'
import type { StoryItem, Scene } from './api'
import GiftIcon from './GiftIcon.vue'

const props = defineProps<{ scene: Scene; contact?: string; records?: boolean }>()
const emit = defineEmits<{ action: [draft: string]; gift: [name: string]; ask: [question: string] }>()
const icons = { 工具: Briefcase, 凭证: Document, 消耗品: Flame, 纪念品: Star, 其他: Box }
const items = computed(() => props.scene.journey?.inventory ?? [])
const held = computed(() => items.value.filter(i => i.held))
const history = computed(() => items.value.flatMap(item =>
  [...item.history].reverse().map(entry => ({ ...entry, name: item.name })),
).sort((a, b) => b.act - a.act || b.turn - a.turn))
const tabs = computed(() => [
  { name: '随身', count: held.value.length },
  { name: '线索', count: props.scene.clues.length },
  { name: '记录', count: history.value.length },
])
const page = ref(props.records ? '记录' : '随身')
const last = (item: StoryItem) => item.history[item.history.length - 1]
</script>

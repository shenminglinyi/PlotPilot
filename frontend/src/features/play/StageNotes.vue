<template>
  <aside class="play-notes">
    <div class="section-heading">
      <h2>{{ run.source.role }}</h2>
      <button class="pp-button" @click="emit('original')">
        <BookOpen />
        原文
      </button>
    </div>
    <p>{{ run.source.goal }}</p>
    <router-link
      v-if="run.source.novel_id"
      class="pp-button return-chapter"
      :to="{ name: 'Chapter', params: { slug: run.source.novel_id, id: run.source.number } }"
    >
      <Back />
      回到第 {{ run.source.number }} 章
    </router-link>
    <small v-if="run.source.strict">改灯前须取得老周核准</small>
    <div class="note-tabs">
      <button :aria-pressed="notes === 'people'" @click="notes = 'people'">
        <People />
        人物 {{ people.length }}
      </button>
      <button :aria-pressed="notes === 'clues'" @click="notes = 'clues'">
        <Search />
        线索 {{ scene.clues.length }}
      </button>
    </div>
    <div :key="scene.id">
      <template v-if="notes === 'people'">
        <div v-for="p in people" class="play-person" :key="p.name">
          <CastPortrait v-if="scene.journey" :name="p.name" />
          <span v-else>{{ Array.from(p.name)[0] }}</span>
          <div>
            <b>{{ p.name }}</b>
            <p v-if="p.caption">{{ p.caption }}</p>
            <p>{{ p.status }}</p>
          </div>
        </div>
        <p v-if="!people.length">暂时只有你一人。</p>
      </template>
      <template v-else>
        <details v-for="c in scene.clues" :key="c.title" class="play-clue">
          <summary>
            {{ c.title }}
            <ChevronDown />
          </summary>
          <small>{{ c.who }}</small>
          <p>{{ c.detail }}</p>
        </details>
        <p v-if="!scene.clues.length">还没有发现线索。</p>
      </template>
    </div>
    <router-link v-if="run.source.prior" class="pp-button" :to="'/play/' + run.source.prior.id">
      <History />
      上一幕 · {{ run.source.prior.ending }}
    </router-link>
    <button v-if="run.mode !== 'offline'" class="pp-button note-model" @click="emit('settings')">
      <Pilot />
      {{ model || '配置模型' }}
      <ChevronDown />
    </button>
    <small v-else>离线模式 · 作者剧本</small>
  </aside>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { Back, BookOpen, ChevronDown, History, People, Pilot, Search } from '@/components/icons'
import type { Run } from './api'
import CastPortrait from './CastPortrait.vue'

const props = defineProps<{ run: Run; model: string; clues?: boolean }>()
const emit = defineEmits<{ original: []; settings: [] }>()
const notes = ref(props.clues ? 'clues' : 'people')
const scene = computed(() => props.run.scene)
const people = computed(() =>
  scene.value.journey?.people.map(p => ({
    ...p,
    caption: [p.relation, p.attitude, p.present ? '在场' : '不在场'].join(' · '),
  })) ?? scene.value.people.map(p => ({ ...p, caption: '' })),
)
</script>

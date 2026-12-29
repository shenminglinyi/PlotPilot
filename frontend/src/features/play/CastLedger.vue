<template>
  <details class="game-cast" :open="wide">
    <summary>
      <People /> 人物关系 <small>{{ journey.people.length }}</small>
      <small v-if="presentNames" class="present-names">{{ presentNames }}</small>
      <ChevronDown class="fold-arrow" />
    </summary>
    <p v-if="!journey.people.length">还没遇见其他人。</p>
    <div v-for="p in journey.people" :key="p.name" class="cast-entry">
      <button type="button" class="person-link" :aria-label="'查看' + p.name + '的人物档案'" @click="emit('phone', p.name, 'profile')">
        <CastPortrait :name="p.name" :here="p.present" />
        <span class="person-bio">
          <strong>{{ p.name }}</strong>
          <small>{{ p.relation }}{{ p.present ? '' : ' · 不在场' }}</small>
        </span>
        <ChevronRight />
      </button>
      <div class="bond-readout">
        <span>{{ p.attitude }}</span>
        <div class="bond-track" aria-hidden="true"><i :style="{ width: p.trust + '%' }" /></div>
        <span :aria-label="'信任 ' + p.trust">{{ p.trust }} / 100</span>
        <b v-if="p.change" :class="p.change > 0 ? 'gain' : 'cost'">{{ signed(p.change) }}</b>
      </div>
      <p v-if="p.intent || p.status" class="cast-signal">{{ p.intent || p.status }}</p>
      <div class="cast-contact">
        <button
          v-if="p.present && !scene.ending"
          class="cast-speak"
          type="button"
          :disabled="busy || (targets.length === 2 && !targets.includes(p.name))"
          :aria-pressed="targets.includes(p.name)"
          :aria-label="'对' + p.name + '说话'"
          @click="emit('talk', p.name)"
        >
          <Check v-if="targets.includes(p.name)" /><Quote v-else />
          {{ targets.includes(p.name) ? '已选中' : '交谈' }}
        </button>
        <button
          class="cast-speak"
          :disabled="busy"
          :aria-label="'给' + p.name + '发消息'"
          @click="emit('phone', p.name, 'chat')"
        >
          <PhoneIcon /> 发消息
        </button>
      </div>
    </div>
  </details>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useMediaQuery } from '@vueuse/core'
import { People, Check, ChevronDown, ChevronRight, Quote } from '@/components/icons'
import { signed, type Journey, type Scene } from './api'
import CastPortrait from './CastPortrait.vue'
import PhoneIcon from './PhoneIcon.vue'

const props = defineProps<{ scene: Scene; journey: Journey; busy: boolean; targets: string[] }>()
const emit = defineEmits<{ talk: [name: string]; phone: [name: string, view: 'profile' | 'chat'] }>()
const wide = useMediaQuery('(min-width: 960px)')
const presentNames = computed(() => props.scene.people.map(p => p.name).join('、'))
</script>

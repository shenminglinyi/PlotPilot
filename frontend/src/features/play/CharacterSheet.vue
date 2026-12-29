<template>
  <div class="profile-sheet">
    <div class="profile-cover" :style="sealColor(person.name)">
      <button class="edit-portrait" :aria-label="'更换' + person.name + '的头像'" @click="emit('portrait')">
        <CastPortrait :name="person.name" /><span>换头像</span>
      </button>
      <h2>{{ person.name }}</h2>
      <small>{{ person.relation }} · {{ person.present ? '在场' : '不在场' }}</small>
      <div class="bond-readout">
        <span>{{ person.attitude }}</span>
        <div class="bond-track"><i :style="{ width: person.trust + '%' }" /></div>
        <span>信任 {{ person.trust }} / 100</span>
      </div>
    </div>
    <section>
      <h3>相遇与近况</h3>
      <dl>
        <template v-if="person.first"><dt>初遇</dt><dd>{{ moment(person.first) }}</dd></template>
        <template v-if="person.last">
          <dt>最近见面</dt><dd>{{ moment(person.last) }} · {{ person.location }}</dd>
        </template>
        <dt>状态</dt><dd>{{ person.status || '尚未见面' }}</dd>
        <dt>公开意图</dt><dd>{{ person.intent || '尚未表明' }}</dd>
      </dl>
    </section>
    <div v-if="problem" class="play-error" role="alert">{{ problem }}<button @click="load">重试</button></div>
    <small v-else-if="!details">正在读取档案…</small>
    <template v-else>
      <section>
        <h3>内心与动机 <small>含幕后设定</small></h3>
        <dl>
          <dt>长期动机</dt><dd>{{ details.traits.drive || '尚未记录' }}</dd>
          <dt>下一步</dt><dd>{{ details.mind.plan || '尚未记录' }}</dd>
          <dt>当前心态</dt><dd>{{ details.mind.outlook || '尚未记录' }}</dd>
          <dt>真实想法</dt><dd>{{ details.traits.subtext || '尚未记录' }}</dd>
          <dt>底线</dt><dd>{{ details.traits.boundary || '尚未记录' }}</dd>
          <dt>知情范围</dt><dd>{{ details.mind.knowledge || '尚未记录' }}</dd>
        </dl>
      </section>
      <section>
        <h3>性格与表达</h3>
        <dl>
          <dt>性格</dt><dd>{{ details.traits.temperament || '尚未记录' }}</dd>
          <dt>说话习惯</dt><dd>{{ details.traits.voice || '尚未记录' }}</dd>
          <template v-if="details.traits.example"><dt>典型台词</dt><dd>{{ details.traits.example }}</dd></template>
        </dl>
      </section>
      <section v-if="Object.keys(details.ties).length">
        <h3>与其他人的关系</h3>
        <dl>
          <template v-for="(tie, name) in details.ties" :key="name">
            <dt>{{ name }}</dt><dd>{{ tie }}</dd>
          </template>
        </dl>
      </section>
      <section v-if="details.facts.length">
        <h3>亲知的旧事</h3>
        <p v-for="fact in details.facts" :key="fact">{{ fact }}</p>
      </section>
      <section>
        <h3>共同记忆</h3>
        <p v-if="!details.memories.length">还没有记录共同经历。</p>
        <p v-for="item in details.memories" :key="item">{{ item }}</p>
      </section>
    </template>
    <section v-if="transfers.length">
      <h3>道具往来</h3>
      <p v-for="(record, i) in transfers" :key="i">
        {{ record.name }} · {{ record.op === 'give' ? '对方收下' : '对方赠予' }}
        <small>{{ moment(record) }}</small>
      </p>
    </section>
    <section v-if="related.length">
      <h3>有关的任务</h3>
      <p v-for="q in related" :key="q.id">{{ q.title }} · {{ taskState(q, !!run.scene.ending) }}</p>
    </section>
    <section>
      <h3>关系变化</h3>
      <p v-if="!person.history.length">还没有记录到信任变化。</p>
      <div v-for="(h, i) in [...person.history].reverse()" :key="i" class="profile-history">
        <small>{{ moment(h) }}{{ h.phone ? ' · 私聊' : '' }}　<b :class="h.change > 0 ? 'gain' : 'cost'">信任 {{ signed(h.change) }}</b></small>
        <p>{{ h.reason }}</p>
      </div>
    </section>
    <div v-if="!run.scene.ending && person.present" class="play-actions">
      <button @click="emit('suggest', person.name, '你接下来有什么打算？')">当面问打算</button>
      <button v-if="person.trust >= 60" @click="emit('suggest', person.name, '我想请你帮个忙，')">向对方求助</button>
      <button v-else @click="emit('suggest', person.name, '你还有什么顾虑？')">了解顾虑</button>
    </div>
  </div>
</template>
<script setup lang="ts">
import { computed, ref, onMounted } from 'vue'
import { formatApiError } from '@/utils/apiError'
import { play, signed, type CharacterDossier, type Run, type StoryPerson } from './api'
import { moment, sealColor, taskState } from './journey'
import CastPortrait from './CastPortrait.vue'
const props = defineProps<{ run: Run; person: StoryPerson }>()
const emit = defineEmits<{ portrait: []; suggest: [name: string, draft: string] }>()
const related = computed(() => props.run.scene.journey?.tasks.filter(q => q.owner === props.person.name) ?? [])
const transfers = computed(() => (props.run.scene.journey?.inventory ?? []).flatMap(item =>
  item.history.filter(h => h.person === props.person.name && (h.op === 'gain' || h.op === 'give'))
    .map(h => ({ ...h, name: item.name })),
).sort((a, b) => b.act - a.act || b.turn - a.turn))
const details = ref<CharacterDossier>()
const problem = ref('')
async function load() {
  problem.value = ''
  try {
    details.value = await play.character(props.run, props.person.name)
  } catch (e) {
    problem.value = formatApiError(e, '没能读到人物档案。')
  }
}
onMounted(load)
</script>

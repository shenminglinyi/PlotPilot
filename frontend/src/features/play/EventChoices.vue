<template>
  <section class="event-choices" aria-label="选择事件">
    <div v-if="events.length > 1" class="event-tabs" role="group" aria-label="本回合可选事件">
      <button
        v-for="(name, i) in events"
        :key="name"
        type="button"
        :aria-pressed="name === active[0]?.event"
        :disabled="busy"
        @click="focus = name"
      >
        <Sparkles v-if="groups.get(name)?.[0]?.bonus" />
        <small v-else>{{ String(i + 1).padStart(2, '0') }}</small>
        {{ name }}
      </button>
    </div>
    <p v-if="events.length > 1 && active[0]?.event" class="event-hook" aria-live="polite">{{ active[0].hint }}</p>
    <div class="play-choices">
      <button
        v-for="c in active"
        class="play-choice"
        :key="c.id"
        :disabled="busy || c.locked"
        @click="emit('choose', c.id)"
      >
        <span>{{ c.title }}<small v-if="run.replays.includes(c.id)">回看</small></span>
        <span v-if="run.scene.board?.meters.length && c.delta" class="effect-list">
          <small v-for="(n, key) in c.delta" :key="key" :class="n > 0 ? 'gain' : 'cost'">
            {{ key }} {{ signed(n) }}
          </small>
          <small v-if="c.outcome" :class="c.outcome === 'loss' ? 'cost' : 'gain'">
            {{ c.outcome === 'loss' ? '将失守' : '将达成目标' }}
          </small>
        </span>
      </button>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { Sparkles } from '@/components/icons'
import { signed, type Choice, type Run } from './api'
const props = defineProps<{ run: Run; busy: boolean }>()
const emit = defineEmits<{ choose: [string] }>()
const focus = defineModel<string>('focus', { required: true })
const groups = computed(() => {
  const byEvent = new Map<string, Choice[]>()
  for (const choice of props.run.scene.choices) {
    if (!choice.event) continue
    const group = byEvent.get(choice.event) ?? []
    group.push(choice)
    byEvent.set(choice.event, group)
  }
  return byEvent
})
const events = computed(() => Array.from(groups.value.keys()))
const active = computed(
  () => groups.value.get(focus.value) ?? groups.value.values().next().value ?? props.run.scene.choices,
)
</script>

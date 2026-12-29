<template>
  <span aria-hidden="true" class="story-medal" :class="{ earned: badge.earned }">
    <svg viewBox="0 0 52 56" fill="none" stroke="currentColor">
      <path d="M15 36 11 53l9-5 6 6 5-6 10 5-4-17" fill="currentColor" fill-opacity=".15" />
      <path d="m26 1 7 4 8 1 3 8 5 7-2 8-1 7-8 4-5 5H19l-6-5-7-4-1-7-2-8 5-7 3-8 8-1Z" fill="var(--night)" />
      <circle cx="26" cy="24" r="18.5" fill="currentColor" fill-opacity=".09" stroke-opacity=".6" />
      <path d="M12 23a14 14 0 0 0 28 0" stroke-dasharray="1 3" />
      <path d="m26 3 2.5 3-2.5 3-2.5-3Z" fill="currentColor" />
    </svg>
    <component :is="icons[badge.id] || Star" />
  </span>
</template>
<script setup lang="ts">
import { type Component } from 'vue'
import { People, Search, Quote, Shield, Flag, Sparkles, Compass, Moon, Star } from '@/components/icons'
import type { StoryBadge } from './api'
defineProps<{ badge: StoryBadge }>()
const icons: Record<string, Component> = {
  meet: People, clue: Search, voices: Quote, trust: Shield,
  task: Flag, echo: Sparkles, goal: Compass, end: Moon,
}
</script>

<template>
  <span class="cast-seal cast-portrait" :class="{ here }" :style="sealColor(name || '我')" aria-hidden="true">
    <img v-if="src && src !== failed" :src="src" alt="" decoding="async" @error="failed = src" />
    <template v-else>{{ Array.from(name || '我')[0] }}</template>
  </span>
</template>
<script setup lang="ts">
import { computed, ref } from 'vue'
import { sealColor } from './journey'
import { usePortraits } from './portraits'

const props = defineProps<{ name: string; here?: boolean }>()
const gallery = usePortraits()
const src = computed(() => gallery.picture(props.name))
const failed = ref('')
</script>
<style scoped>
.cast-portrait { outline-offset: 2px }
.cast-portrait img { display: block; width: 100%; height: 100%; min-height: 0; min-width: 0; border-radius: inherit; object-fit: cover }
</style>

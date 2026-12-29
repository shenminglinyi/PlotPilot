<template>
  <button
    class="fog-sound"
    :aria-label="on ? '关闭环境音效' : '开启环境音效'"
    :title="on ? '关闭环境音效' : '开启环境音效'"
    :aria-pressed="on"
    @click="on = !on"
  >
    <svg
      width="23"
      height="23"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      stroke-width="1.5"
      stroke-linecap="round"
      stroke-linejoin="round"
      aria-hidden="true"
    >
      <path d="M3 9h4l5-4v14l-5-4H3z" />
      <path v-if="on" d="M15.5 8.5a5 5 0 010 7M18.5 5.5a9 9 0 010 13" />
      <path v-else d="M16 10l5 5m0-5-5 5" />
    </svg>
  </button>
</template>
<script setup lang="ts">
const on = defineModel<boolean>({ required: true })
</script>

<template>
  <button type="button" class="pp-nav" title="线上提示词广场" aria-label="线上提示词广场" :disabled="opening" @click="openSquare">
    <World /><span>线上提示词广场</span>
  </button>
</template>

<script setup lang="ts">
import { World } from '@/components/icons'
import { ref } from 'vue'
import { useRouter } from 'vue-router'

const router = useRouter()
const opening = ref(false)

function openSquare(): void {
  opening.value = true
  void router.push('/square').finally(() => {
    opening.value = false
  })
}
</script>

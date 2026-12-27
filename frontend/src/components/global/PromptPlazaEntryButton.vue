<template>
  <router-link v-if="appearance === 'sidebar'" class="pp-nav" to="/tools" title="我的工具 · 提示词库">
    <Prompt /><span>我的工具</span>
  </router-link>
  <n-modal v-else :show="visible" :mask-closable="false" @update:show="close">
    <div class="tools-modal" role="dialog" aria-label="我的工具">
      <PromptPlaza ref="panel" embedded :initial-key="initialKey" @close="close" />
    </div>
  </n-modal>
</template>

<script setup lang="ts">
import { defineAsyncComponent, ref, watch } from 'vue'
import { NModal } from 'naive-ui'
import { Prompt } from '@/components/icons'
import { usePromptPlazaBridge } from '@/stores/promptPlazaBridge'

const PromptPlaza = defineAsyncComponent(() => import('../workbench/PromptPlaza.vue'))
const props = withDefaults(defineProps<{ appearance?: 'sidebar' | 'topbar' }>(), { appearance: 'sidebar' })
const panel = ref<InstanceType<typeof PromptPlaza>>()
const visible = ref(false)
const initialKey = ref('')
const bridge = usePromptPlazaBridge()

function open(key = '') {
  initialKey.value = key
  visible.value = true
}

async function close() {
  if (!panel.value || await panel.value.canLeave()) visible.value = false
}

watch(() => bridge.shouldOpenPlaza, pending => {
  if (pending && props.appearance === 'topbar') open(bridge.consumeOpenRequest() ?? '')
}, { immediate: true })
defineExpose({ open })
</script>

<style scoped>
.tools-modal {
  width: min(96vw, 1400px);
  height: min(92dvh, 980px);
  border-radius: 16px;
  overflow: hidden;
  background: var(--app-surface);
  box-shadow: var(--app-shadow-lg);
}
</style>

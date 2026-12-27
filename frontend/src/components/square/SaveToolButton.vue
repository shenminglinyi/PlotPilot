<template>
  <router-link v-if="savedKey" class="pp-button primary" :to="toolPath(savedKey)">
    <ArrowRight />打开已保存模板
  </router-link>
  <button v-else class="pp-button primary" :disabled="busy || !draft.user_template?.trim()" @click="save">
    <Plus />{{ busy ? '正在保存…' : label }}
  </button>
</template>
<script setup lang="ts">
import { onScopeDispose, ref } from 'vue'
import { isAxiosError } from 'axios'
import { useRouter } from 'vue-router'
import { useMessage } from 'naive-ui'
import { ArrowRight, Plus } from '@/components/icons'
import { promptPlazaApi, type CreateNodePayload } from '@/api/llmControl'

const props = defineProps<{ draft: CreateNodePayload; label: string; savedKey?: string; stay?: boolean }>()
const emit = defineEmits<{ saved: [key: string]; pending: [value: boolean] }>()
const message = useMessage()
const busy = ref(false)
const router = useRouter()
let active = true
onScopeDispose(() => { active = false })
const toolPath = (node: string) => ({ path: '/tools', query: { node } })

async function save() {
  if (busy.value || props.savedKey) return
  busy.value = true
  emit('pending', true)
  let key: string
  try {
    const { node } = await promptPlazaApi.createNode(props.draft)
    key = node.node_key
    emit('saved', key)
  } catch (err) {
    const detail = isAxiosError(err) ? err.response?.data?.detail : undefined
    message.error(typeof detail === 'string' ? detail : '保存失败，请检查本地服务。')
    return
  } finally {
    busy.value = false
    emit('pending', false)
  }
  // The template already exists even if another draft prevents navigation.
  message.success('已保存到我的工具')
  if (active && !props.stay) {
    await router.push(toolPath(key)).catch(() => message.warning('模板已保存，可从「我的工具」打开。'))
  }
}
</script>

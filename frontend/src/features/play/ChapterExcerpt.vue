<template>
  <n-modal
    :show="true"
    preset="card"
    title="从入戏带回一段草稿"
    class="play-modal"
    :closable="!busy"
    @update:show="close"
    :mask-closable="false"
    :close-on-esc="false"
  >
    <form class="play-form" @submit.prevent="insert">
      <div v-if="error" role="alert" class="play-error">{{ error }}</div>
      <template v-if="offset">
        <small>在这句话后插入，保留下方原文</small>
        <div class="play-context">{{ letters.slice(Math.max(0, offset - 100), offset).join('') }}</div>
        <label>
          待插入的正文
          <textarea rows="7" v-model="draft"></textarea>
        </label>
        <div class="play-context">{{ letters.slice(offset, offset + 100).join('') || '（章末）' }}</div>
      </template>
      <div v-else-if="!error">正在核对原文…</div>
      <div class="play-actions end">
        <button type="button" class="pp-button" :disabled="busy" @click="close">取消</button>
        <button type="submit" class="pp-button primary" :disabled="!offset || !!error || !draft.trim() || busy">
          确认插入并保存
        </button>
      </div>
    </form>
  </n-modal>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NModal } from 'naive-ui'
import { play, excerpt } from './api'
import './play.css'

const props = defineProps<{ content: string; novelId: string; number: number }>()
const emit = defineEmits<{ insert: [string] }>()
const route = useRoute()
const router = useRouter()
const letters = computed(() => Array.from(props.content))
const offset = ref(0)
const error = ref('')
const draft = ref('')
const busy = ref(false)
let revision = ''
const close = () => {
  const query = { ...route.query }
  delete query.playRun
  delete query.clip
  void router.replace({ path: route.path, query })
}
async function matches() {
  const current = await play.source(props.novelId, props.number)
  if (current.revision === revision && current.content === props.content) return true
  error.value = '原文已有变化，已停止插入。请回到本局草稿复制后手动编辑。'
  return false
}
onMounted(async () => {
  try {
    const run = await play.resume(String(route.query.playRun))
    const clip = run.clips.find((c) => c.id === route.query.clip)
    const s = run.source
    if (!clip || s.novel_id !== props.novelId || s.number !== props.number || !s.revision || !s.offset) {
      error.value = '没有找到对应本章的草稿。'
      return
    }
    revision = s.revision
    if (await matches()) {
      offset.value = s.offset
      draft.value = excerpt(clip)
    }
  } catch {
    error.value = '读取草稿失败，请重新打开。'
  }
})
async function insert() {
  if (!offset.value || busy.value || error.value || !draft.value.trim()) return
  busy.value = true
  try {
    if (!(await matches())) return
    const before = letters.value.slice(0, offset.value).join('')
    const after = letters.value.slice(offset.value).join('')
    emit(
      'insert',
      before + '\n\n' + draft.value.trim() + (after && !after.startsWith('\n\n') ? '\n\n' : '') + after,
    )
    close()
  } catch {
    error.value = '未能核对原文，请重新打开。'
  } finally {
    busy.value = false
  }
}
</script>

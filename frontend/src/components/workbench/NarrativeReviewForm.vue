<template>
  <div class="review">
    <n-button v-if="!editing" size="small" secondary type="primary" @click="begin">
      {{ ending ? '核对全书结局' : '记录本卷必达节点' }}
    </n-button>
    <template v-else>
      <p>{{ ending ? '核对核心冲突、人物去向和结局。' : '本卷已定稿章节：' + (volume?.written_chapters.join('、') || '暂无') }}</p>
      <div v-for="(row, index) in rows" :key="row.id" class="entry">
        <strong>{{ row.label || '剧情节点 ' + (index + 1) }}</strong>
        <n-input v-model:value="row.description" :aria-label="row.label || '节点描述'" placeholder="简述需要兑现的情节" />
        <n-input v-model:value="row.refs" aria-label="证据章号" placeholder="已读过的证据章号，用逗号分隔" />
        <n-checkbox v-model:checked="row.resolved">已核对当前正文，确认兑现</n-checkbox>
      </div>
      <n-button v-if="!ending" size="small" @click="add">添加节点</n-button>
      <p v-if="error" role="alert">{{ error }}</p>
      <div class="actions">
        <n-button size="small" :disabled="busy" @click="editing = false">取消</n-button>
        <n-button size="small" type="primary" :loading="busy" @click="save">保存验收</n-button>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { saveNarrativeReview, type NarrativeReport, type ReviewedItem } from '@/api/narrativeProgress'

const props = defineProps<{ slug: string; report: NarrativeReport; groupId: string }>()
const emit = defineEmits<{ saved: [] }>()
const ending = computed(() => props.groupId === 'ending')
const volume = computed(() => ending.value ? props.report.volumes.at(-1)
  : props.report.volumes.find(v => 'volume-' + v.id === props.groupId))
const editing = ref(false)
const busy = ref(false)
const error = ref('')
const revision = ref('')

function draft(id: string, label = '', item?: ReviewedItem) {
  return { id: item?.id || id, label, description: item?.description ?? '',
    refs: item?.evidence_chapters?.join(', ') ?? '', resolved: !!item?.evidence_current,
    required: item?.required ?? true, passages: item?.evidence_passages ?? [] }
}
const rows = ref<ReturnType<typeof draft>[]>([])
function add() {
  rows.value.push(draft('milestone-' + Date.now() + '-' + rows.value.length))
}
function begin() {
  error.value = ''
  revision.value = props.report.plan_revision
  const review = props.report.ending_review
  rows.value = ending.value ? [
    draft('core', '核心冲突', review?.core_conflict),
    draft('characters', '人物去向', review?.character_outcomes),
    draft('ending', '结局', review?.ending),
    ...(review?.required_promises ?? []).map(item => draft(item.id, '核心承诺', item)),
  ] : (volume.value?.milestones ?? []).map(item => draft(item.id, '', item))
  if (!rows.value.length) add()
  editing.value = true
}
async function save() {
  if (busy.value || !volume.value) return
  if (revision.value !== props.report.plan_revision) {
    error.value = '书稿或规划已更新，请取消后重新核对。'
    return
  }
  const items = rows.value.map(row => {
    const refs = [...new Set(row.refs.trim().split(/[,，、\s]+/).filter(Boolean).map(Number))]
    return { id: row.id, description: row.description.trim(), required: row.required,
      status: row.resolved ? 'resolved' : 'open', evidence_chapters: refs,
      evidence_passages: row.passages.filter(p => refs.includes(p.chapter_number)) }
  })
  if (items.some(i => !i.description || (i.status === 'resolved' && !i.evidence_chapters.length)
    || i.evidence_chapters.some(n => !Number.isSafeInteger(n) || n < 1))) {
    error.value = '请填写描述，已兑现的项目还需填写有效的证据章号。'
    return
  }
  const last = props.report.volumes.reduce((n, v) => v.written_chapters.reduce((a, b) => Math.max(a, b), n), 0)
  const changes = ending.value ? { ending_review: {
    reviewed_through_chapter: last, core_conflict: items[0], character_outcomes: items[1], ending: items[2],
    required_promises: items.slice(3), open_ending_notes: props.report.ending_review?.open_ending_notes ?? [],
  } } : { milestones: items }
  busy.value = true
  try {
    await saveNarrativeReview(props.slug, volume.value.id, revision.value, changes)
    editing.value = false
    emit('saved')
  } catch {
    error.value = '未保存，请核对证据章号及正文版本，必要时刷新后重试。'
  } finally { busy.value = false }
}
</script>

<style scoped>
.review { margin: 12px 0; }
.entry { display: grid; gap: 8px; padding: 12px 0; border-top: 1px solid var(--n-border-color); }
.actions { display: flex; justify-content: end; gap: 8px; }
[role="alert"] { color: var(--n-error-color, #ba443c); }
</style>

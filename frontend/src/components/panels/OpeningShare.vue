<template>
  <n-button size="small" secondary @click="open">开书资料与分享</n-button>
  <n-modal
    v-model:show="show"
    title="开书资料与分享"
    preset="card"
    style="width: min(700px, 94vw)"
    :closable="!busy"
    :mask-closable="!busy"
    :close-on-esc="!busy"
  >
    <n-spin :show="loading">
      <n-space vertical :size="12">
        <n-alert v-if="loadError" type="error"
          >无法读取本地开书资料。<n-button text @click="open">重试</n-button></n-alert
        >
        <template v-else-if="!loading">
          <n-radio-group v-model:value="kind" :disabled="busy">
            <n-radio-button value="book_seed">三步设定</n-radio-button>
            <n-radio-button value="writing_style">正文文风</n-radio-button>
          </n-radio-group>
          <div class="hint">
            {{
              kind === 'book_seed'
                ? hasSeed
                  ? '以下是开书时保存的三份设定，将整套分享。'
                  : '旧作没有开书存档，可填写三份设定后分享。'
                : '只分享下面的文风说明，默认使用当前文风。'
            }}
            这里的修改仅用于本次分享，不改动作品。
          </div>
          <div class="materials">
            <label v-for="key in fields" :key="key"
              >{{ labels[key] }}
              <n-input
                v-model:value="draft[key]"
                type="textarea"
                :disabled="busy"
                :maxlength="key === 'style' ? 12000 : 24000"
                :autosize="{ minRows: 3, maxRows: 10 }"
                show-count
              />
            </label>
          </div>
          <n-input v-model:value="meta.title" placeholder="广场展示标题" :maxlength="120" :disabled="busy" />
          <n-input
            v-model:value="meta.summary"
            placeholder="一句话介绍这份资源"
            :maxlength="2000"
            :disabled="busy"
          />
          <n-checkbox v-model:checked="agreed" :disabled="busy">
            我有权公开这些内容，审核通过后其他作者可导入使用。不会上传章节正文。
          </n-checkbox>
          <n-space v-if="!session?.logged_in">
            <n-input
              v-model:value="username"
              :disabled="busy"
              placeholder="广场账号"
              autocomplete="username"
            />
            <n-input
              v-model:value="password"
              :disabled="busy"
              type="password"
              placeholder="密码"
              autocomplete="current-password"
            />
            <n-button :disabled="busy || !username.trim() || !password" @click="login">登录广场</n-button>
          </n-space>
          <n-alert v-if="error" type="warning">{{ error }}</n-alert>
          <n-space justify="space-between" align="center">
            <span class="hint">{{ session?.display_name || session?.username || '登录后可提交审核' }}</span>
            <n-button type="primary" :disabled="!canSubmit || busy" :loading="busy" @click="submit"
              >提交广场审核</n-button
            >
          </n-space>
        </template>
      </n-space>
    </n-spin>
  </n-modal>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import {
  NAlert,
  NButton,
  NCheckbox,
  NInput,
  NModal,
  NRadioButton,
  NRadioGroup,
  NSpace,
  NSpin,
  useMessage,
} from 'naive-ui'
import {
  fetchCloudSession,
  loginCloudSession,
  submitSquareMaterial,
  type CloudSessionStatus,
  type MaterialSubmission,
} from '@/api/cloudSquare'
import { novelApi } from '@/api/novel'
import { buildSubmission, emptyOpening, labels, seedKeys } from '@/domain/opening'

const props = defineProps<{ novelId: string; currentStyle: string }>()
const message = useMessage()
const show = ref(false)
const kind = ref<MaterialSubmission['kind']>('book_seed')
const fields = computed(() => (kind.value === 'book_seed' ? seedKeys : (['style'] as const)))
const hasSeed = ref(false)
const draft = ref(emptyOpening())
const metadata = reactive({
  book_seed: { title: '', summary: '' },
  writing_style: { title: '', summary: '' },
})
const meta = computed(() => metadata[kind.value])
const session = ref<CloudSessionStatus>()
const username = ref('')
const password = ref('')
const error = ref('')
const loadError = ref(false)
const agreed = ref(false)
const loading = ref(false)
const busy = ref(false)
let nonce = ''
const canSubmit = computed(
  () =>
    session.value?.logged_in &&
    session.value.session_revision &&
    agreed.value &&
    meta.value.title.trim() &&
    meta.value.summary.trim() &&
    fields.value.every((k) => draft.value[k].trim()),
)
watch(
  [kind, draft, metadata],
  () => {
    nonce = ''
    agreed.value = false
    error.value = ''
  },
  { deep: true },
)
watch(show, (visible) => {
  if (!visible) password.value = ''
})

async function open() {
  loading.value = show.value = true
  loadError.value = false
  session.value = undefined
  kind.value = 'book_seed'
  metadata.book_seed = { title: '', summary: '' }
  metadata.writing_style = { title: '', summary: '' }
  try {
    const opening = await novelApi.getOpening(props.novelId)
    hasSeed.value = !!opening
    draft.value = { ...(opening || emptyOpening()), style: props.currentStyle.trim() || opening?.style || '' }
    session.value = await fetchCloudSession().catch(() => undefined)
  } catch {
    loadError.value = true
  } finally {
    loading.value = false
  }
}
async function login() {
  busy.value = true
  error.value = ''
  try {
    session.value = await loginCloudSession(username.value.trim(), password.value)
  } catch (e) {
    error.value = e instanceof Error ? e.message : '登录失败'
  } finally {
    password.value = ''
    busy.value = false
  }
}
async function submit() {
  if (!canSubmit.value || busy.value || !session.value?.session_revision) return
  busy.value = true
  error.value = ''
  try {
    nonce ||= crypto.randomUUID()
    await submitSquareMaterial(
      buildSubmission(kind.value, draft.value, meta.value.title, meta.value.summary, nonce),
      session.value.session_revision,
    )
    message.success('已提交广场审核')
    show.value = false
  } catch (e) {
    error.value = e instanceof Error ? e.message : '提交失败，请重试'
    session.value = await fetchCloudSession().catch(() => undefined)
  } finally {
    busy.value = false
  }
}
</script>
<style scoped>
.materials {
  display: grid;
  gap: 12px;
  max-height: 38vh;
  overflow: auto;
}
.hint {
  font-size: var(--font-size-caption);
  color: var(--app-text-secondary);
}
</style>

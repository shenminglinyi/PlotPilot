<template>
  <section class="opening">
    <header>
      <strong>开书资料</strong>
      <n-button size="small" secondary type="primary" :disabled="disabled" @click="open('all')"
        >从广场导入</n-button
      >
    </header>
    <p>只写一句创意也可以。AI 会补齐空缺，四份资料随作品保存在本地。</p>
    <div class="fields">
      <button
        v-for="key in openingKeys"
        :key="key"
        type="button"
        :disabled="disabled"
        :class="{ selected: model[key] }"
        @click="open(key)"
      >
        <strong>{{ labels[key] }}</strong>
        <span>{{ names[key] || (model[key] ? '已填写' : '自动生成') }}</span>
      </button>
    </div>
    <n-modal
      v-model:show="show"
      preset="card"
      title="从广场导入"
      style="width: min(740px, 95vw)"
      @after-leave="controller?.abort()"
    >
      <n-space vertical :size="12">
        <n-space>
          <n-button
            v-for="k in modes"
            :key="k"
            size="small"
            :type="mode === k ? 'primary' : 'default'"
            @click="open(k)"
          >
            {{ k === 'all' ? '整套设定' : labels[k] }}
          </n-button>
        </n-space>
        <template v-if="draft">
          <strong>{{ draftName }}</strong>
          <div class="preview">
            <label v-for="k in fields" :key="k"
              >{{ labels[k] }}
              <n-input
                v-model:value="draft[k]"
                type="textarea"
                :maxlength="k === 'style' ? 12000 : 24000"
                :autosize="{ minRows: fields.length === 1 ? 9 : 3, maxRows: 10 }"
              />
            </label>
          </div>
          <n-space justify="end">
            <n-button @click="browse()">换一份</n-button>
            <n-button v-if="fields.some((k) => model[k])" @click="clear">恢复自动生成</n-button>
            <n-button type="primary" :disabled="!fields.every((k) => draft?.[k]?.trim())" @click="apply">
              {{ mode === 'all' ? '导入三份设定' : '确认使用' }}
            </n-button>
          </n-space>
        </template>
        <template v-else>
          <div class="tools">
            <n-radio-group v-if="mode === 'style'" v-model:value="official" @update:value="browse()">
              <n-radio-button :value="true">官方</n-radio-button>
              <n-radio-button :value="false">社区</n-radio-button>
            </n-radio-group>
            <n-input
              v-model:value="q"
              clearable
              placeholder="搜索标题或简介"
              @keyup.enter="browse()"
              @clear="clearSearch"
            />
            <n-button @click="browse()">搜索</n-button>
          </div>
          <p v-if="mode !== 'style'">
            从已公开的三步设定中选取{{
              mode === 'all' ? '整套资料，保留已选文风' : labels[mode] + '，保留其他选择'
            }}。
          </p>
          <n-alert v-if="error" type="warning"
            >{{ error }} <n-button text @click="browse()">重试</n-button></n-alert
          >
          <n-spin :show="loading">
            <div class="results">
              <button v-for="row in rows" :key="row.id" :disabled="loading" @click="select(row)">
                <strong>{{ row.asset.title }}</strong
                ><small>{{ row.author }}</small>
                <span>{{ row.asset.summary }}</span>
              </button>
              <n-empty
                v-if="!rows.length && !loading && !error"
                description="暂无匹配资源，可切换来源或返回自动生成"
              />
              <n-button v-if="next" :disabled="loading" @click="browse(next)">加载更多</n-button>
            </div>
          </n-spin>
        </template>
      </n-space>
    </n-modal>
  </section>
</template>
<script setup lang="ts">
import { computed, onBeforeUnmount, ref } from 'vue'
import { NAlert, NButton, NEmpty, NInput, NModal, NRadioButton, NRadioGroup, NSpace, NSpin } from 'naive-ui'
import {
  fetchCloudSession,
  fetchSquareAssets,
  fetchSquareCommunity,
  fetchSquareCommunityDetail,
  type SquareAsset,
} from '@/api/cloudSquare'
import { emptyOpening, labels, openingKeys, readMaterial, seedKeys, type Opening } from '@/domain/opening'

defineProps<{ disabled: boolean }>()
const model = defineModel<Opening>({ required: true })
const modes = ['all', ...openingKeys] as const
type Mode = (typeof modes)[number]
type Row = { id: string; asset: SquareAsset; author: string }
const names = ref(emptyOpening())
const mode = ref<Mode>('all')
const fields = computed(() => (mode.value === 'all' ? seedKeys : [mode.value]))
const show = ref(false)
const q = ref('')
const official = ref(false)
const draft = ref<Partial<Opening>>()
const draftName = ref('')
const next = ref('')
const loading = ref(false)
const rows = ref<Row[]>([])
const error = ref('')
let revision = ''
let controller: AbortController | undefined
onBeforeUnmount(() => controller?.abort())

function open(key: Mode) {
  controller?.abort()
  mode.value = key
  official.value = key === 'style'
  show.value = true
  q.value = ''
  if (key !== 'all' && model.value[key]) {
    draft.value = { [key]: model.value[key] }
    draftName.value = names.value[key]
  } else void browse()
}
async function request(action: (signal: AbortSignal) => Promise<void>) {
  controller?.abort()
  controller = new AbortController()
  const signal = controller.signal
  loading.value = true
  error.value = ''
  try {
    await action(signal)
  } catch (e) {
    if (!signal.aborted) error.value = e instanceof Error ? e.message : '广场加载失败'
  } finally {
    if (!signal.aborted) loading.value = false
  }
}
function clearSearch() {
  q.value = ''
  void browse()
}

async function browse(cursor = '') {
  draft.value = undefined
  if (!cursor) rows.value = []
  next.value = ''
  await request(async (signal) => {
    if (!cursor) {
      const session = await fetchCloudSession()
      if (signal.aborted) return
      revision = session.session_revision ?? ''
    }
    const query = { q: q.value.trim(), cursor, limit: 24 }
    if (official.value) {
      const page = await fetchSquareAssets({ ...query, use: 'writing_style' }, signal, revision)
      if (signal.aborted) return
      rows.value.push(...page.assets.map((asset) => ({ id: asset.id, asset, author: '官方文风' })))
      next.value = page.next_cursor || ''
    } else {
      const page = await fetchSquareCommunity(
        mode.value === 'style' ? { ...query, zone: 'writing_style' } : { ...query, kind: 'book_seed' },
        signal, revision,
      )
      if (signal.aborted) return
      for (const row of page.assets) {
        if (!row.asset || row.review_status !== 'approved') continue
        const workspace = mode.value === 'style' && row.visibility === 'workspace'
        if (!workspace && row.visibility !== 'public') continue
        const author = row.author?.pen_name || row.author?.display_name || '社区作者'
        rows.value.push({ id: row.id, asset: row.asset, author: workspace ? '工作区 · ' + author : author })
      }
      next.value = page.next_cursor || ''
    }
  })
}
function select(row: Row) {
  return request(async (signal) => {
    const asset = official.value
      ? row.asset
      : (await fetchSquareCommunityDetail(row.id, signal, mode.value === 'style' ? undefined : 'open_book', revision))
          .asset
    if (signal.aborted) return
    if (!asset) throw new Error('未获取到资源正文')
    draft.value = readMaterial(asset, mode.value)
    draftName.value = asset.title + ' · ' + row.author
  })
}
function clear() {
  for (const key of fields.value) {
    model.value[key] = ''
    names.value[key] = ''
  }
  show.value = false
}
function apply() {
  for (const key of fields.value) {
    model.value[key] = draft.value?.[key]?.trim() || ''
    names.value[key] = draftName.value
  }
  show.value = false
}
</script>
<style scoped>
header,
.tools {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}
.tools .n-input {
  min-width: 120px;
  flex: 1;
}
p,
small,
button span {
  color: var(--app-text-secondary);
  font-size: var(--font-size-caption);
}
p {
  margin: 4px 0 10px;
}
.fields {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(132px, 1fr));
  gap: 8px;
}
.fields button,
.results button:not(.n-button) {
  display: block;
  width: 100%;
  text-align: left;
  padding: 10px 12px;
  border: 1px solid var(--app-border, #8884);
  border-radius: 8px;
  color: inherit;
  background: transparent;
  cursor: pointer;
}
.fields button:hover,
.fields .selected,
.results button:not(.n-button):hover {
  border-color: var(--app-primary, currentColor);
  background: #8881;
}
button span {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
small {
  margin-left: 12px;
}
.preview,
.results {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 10px;
  max-height: 48vh;
  overflow: auto;
}
.results {
  min-height: 132px;
  align-content: start;
}
</style>

<template>
  <div class="library-shell">
    <StatsSidebar :count="books.length" :chapters="totals.chapters" :words="totals.words" @home="resetLibrary" />
    <main ref="main" class="library-scroll">
      <div class="library-content" :class="{ 'with-shelf': showShelf }">
        <header class="library-header">
          <h1>我的作品</h1>
          <div class="tools">
            <label class="library-search">
              <Search :size="17" />
              <input ref="search" v-model="searchQuery" type="search" placeholder="搜索作品、类型" aria-label="搜索作品、类型" aria-keyshortcuts="Control+K Meta+K" />
              <kbd v-if="!searchQuery">Ctrl K</kbd>
            </label>
            <button v-if="books.length" class="pp-button primary" @click="openCreateModal"><Plus />新建作品</button>
          </div>
        </header>

        <div v-if="loadError" class="read-error" role="alert">
          <CircleAlert :size="20" /><span>{{ loadError }}</span>
          <button class="pp-button" :disabled="loading" @click="fetchBooks">重新读取</button>
        </div>
        <div v-if="loading && !books.length" class="library-state" role="status"><n-spin />正在读取作品…</div>
        <template v-else-if="books.length || !loadError">
          <section v-if="!searchQuery && !stage && !managing" class="flight" :class="{ first: !featured }">
            <template v-if="featured">
              <p class="eyebrow"><Bookmark :size="16" />{{ recent?.slug === featured.slug ? '最近打开' : '作品速览' }}</p>
              <h2 :title="featured.title">{{ featured.title }}</h2>
              <p class="metadata">{{ featured.stage_label }}　/　{{ featured.chapter_count }} 章　/　{{ formatWords(featured) }} 字</p>
              <button class="pp-button primary" @click="navigateToBook(featured.slug)">{{ actionFor(featured) }}<ArrowRight /></button>
            </template>
            <template v-else>
              <p class="eyebrow"><Quill :size="18" />墨枢 · 创作空间</p>
              <h2>写下故事的第一笔</h2>
              <p class="metadata">从一段梗概开始，构思人物、世界和章节。</p>
              <button class="pp-button primary" @click="openCreateModal"><Plus />创建第一部作品</button>
            </template>
          </section>

          <section v-if="books.length" aria-label="作品库">
            <div class="shelf-toolbar">
              <div class="filters" aria-label="按阶段筛选">
                <button v-for="option in stages" :key="option.value" :aria-pressed="stage === option.value"
                  @click="stage = option.value">{{ option.name }} <small>{{ option.count }}</small></button>
              </div>
              <div class="tools">
                <template v-if="managing">
                  <button class="pp-button" @click="toggleAll">{{ allSelected ? '取消全选' : '全选' }}</button>
                  <button class="pp-button danger" :disabled="!selected.length || deleting" @click="requestDeleteBooks(selected)">
                    <Trash />删除所选 ({{ selected.length }})
                  </button>
                  <button class="pp-button" @click="managing = false">完成</button>
                </template>
                <template v-else>
                  <button class="pp-link" title="刷新作品" aria-label="刷新作品" :disabled="loading" @click="fetchBooks"><Refresh :class="{ 'pp-spin': loading }" /></button>
                  <button class="pp-button" @click="managing = true"><Checklist />管理</button>
                  <div class="pp-options" role="group" aria-label="显示方式">
                    <button class="pp-choice" :aria-pressed="mode === 'deck'" @click="mode = 'deck'"><Library />书架</button>
                    <button class="pp-choice" :aria-pressed="mode === 'list'" @click="mode = 'list'"><Rows />列表</button>
                  </div>
                </template>
              </div>
            </div>
            <div v-if="!filteredBooks.length" class="library-state" role="status">
              <Search :size="32" />没有符合条件的作品
              <button class="pp-button" @click="clearFilters">清除筛选</button>
            </div>
            <ProjectDeck v-else-if="showShelf" :books="filteredBooks" :initial-slug="featured?.slug" :busy="deleting"
              @open="navigateToBook" @delete="requestDeleteBooks([$event])" @new-book="openCreateModal" />
            <ul v-else class="works">
              <li v-for="book in filteredBooks" :key="book.slug" :class="{ checked: selectedSet.has(book.slug) }">
                <input v-if="managing" v-model="selected" type="checkbox" :value="book.slug" :aria-label="'选择' + book.title" />
                <button class="work" @click="managing ? selectBook(book.slug) : navigateToBook(book.slug)">
                  <span class="cover" :data-tone="book.tone"><component :is="covers[book.tone]" :size="24" /></span>
                  <span class="work-info">
                    <strong :title="book.title">{{ book.title }}</strong>
                    <small>{{ book.genre || '未分类' }}</small>
                  </span>
                  <span class="stage" :data-stage="book.stage">{{ book.stage_label }}</span>
                  <span class="progress">
                    <small>{{ book.chapter_count }}<template v-if="book.target_chapters"> / {{ book.target_chapters }}</template> 章</small>
                    <progress v-if="book.target_chapters" :value="book.chapter_count" :max="book.target_chapters" aria-label="章节进度" />
                  </span>
                  <span class="words">{{ formatWords(book) }} 字</span>
                  <ArrowRight v-if="!managing" class="forward" :size="18" />
                </button>
                <button v-if="!managing" class="pp-link danger remove" :aria-label="'删除' + book.title" title="删除作品" @click="requestDeleteBooks([book.slug])"><Trash /></button>
              </li>
            </ul>
          </section>
        </template>
      </div>
    </main>
    <!-- 新建书目弹层：大表单从主页搬进对话框，主页面保持一屏（header + 书目网格） -->
    <n-modal
      v-model:show="createModalOpen"
      preset="card"
      class="create-modal"
      :style="{ width: 'min(760px, 94vw)' }"
      :bordered="false"
      :mask-closable="!creating"
      :close-on-esc="!creating"
      :segmented="{ footer: 'soft' }"
    >
      <template #header>
        <div class="create-title-wrap">
          <n-icon :component="Plus" :size="18" class="create-icon" />
          <span class="create-title">新建作品　{{ creationStep }} / 2</span>
        </div>
      </template>
      <div class="create-modal-body">
        <n-space vertical :size="16">
          <template v-if="creationStep === 1">
          <n-form-item label="作品名称" :show-feedback="false">
            <n-input v-model:value="newBook.title" placeholder="可选，留空时从梗概提取" :disabled="creating" />
          </n-form-item>
          <div v-if="!newBook.title.trim() && newBook.premise.trim()" class="title-preview">
            <span>将使用《{{ proposedTitle }}》</span>
            <n-button size="small" text type="primary" :disabled="creating" @click="newBook.title = proposedTitle">编辑书名</n-button>
          </div>
          <strong>故事梗概</strong>
          <n-input
            ref="createInputRef"
            v-model:value="newBook.premise"
            type="textarea"
            placeholder="主人公是谁，想要什么，又遇到了什么阻碍？"
            :rows="5"
            :disabled="creating"
            size="large"
            class="premise-input"
            show-count
            :maxlength="PREMISE_MAX_LEN"
          />

          <div v-show="!showAdvanced" class="length-tier-block">
            <div class="length-tier-label">目标篇幅</div>
            <n-radio-group v-model:value="lengthTier" name="lengthTier" class="length-tier-group">
              <n-space :size="14" :wrap="true" align="flex-start" class="length-tier-space">
                <n-radio
                  v-for="opt in lengthTierOptions"
                  :key="opt.value"
                  :value="opt.value"
                  :disabled="creating"
                  class="length-tier-radio"
                >
                  <div class="length-tier-option-inner">
                    <span class="length-tier-title">{{ opt.title }}</span>
                    <span class="length-tier-hint">{{ opt.hint }}</span>
                  </div>
                </n-radio>
              </n-space>
            </n-radio-group>
          </div>

          <div v-show="showAdvanced" class="advanced-settings">
            <n-alert type="info" :show-icon="true" style="margin-bottom: 12px; font-size: var(--font-size-caption)">
              自定义章数与每章字数时，不再使用「目标篇幅」档位推导；结构提示仍会在后台写入梗概供模型使用。
            </n-alert>
            <n-grid :cols="2" :x-gap="16" :y-gap="16" responsive="screen">
              <n-gi>
                <n-form-item label="章节数">
                  <n-input-number v-model:value="newBook.chapters" :min="1" :max="9999" class="w-full" placeholder="默认 100 章" />
                </n-form-item>
              </n-gi>
              <n-gi>
                <n-form-item label="每章字数">
                  <n-input-number v-model:value="newBook.words" :min="500" :max="20000" :step="500" class="w-full" />
                </n-form-item>
              </n-gi>
            </n-grid>
          </div>
          </template>
          <template v-else>
          <div class="taxonomy-block">
            <div class="taxonomy-block-head">
              <span class="taxonomy-block-title">市场分区</span>
              <span class="taxonomy-block-sub">选定大类和主题后，可逐项调整世界观与写作规则。</span>
            </div>
            <MarketTaxonomyPicker
              v-model:genre="newBook.genre"
              v-model:worldPreset="newBook.worldPreset"
              v-model:storyStructure="newBook.storyStructure"
              v-model:pacingControl="newBook.pacingControl"
              v-model:writingStyle="newBook.writingStyle"
              v-model:specialRequirements="newBook.specialRequirements"
              :disabled="creating"
            />
          </div>

          </template>
        </n-space>
      </div>
      <template #action>
        <div class="create-modal-footer">
          <n-button v-if="creationStep === 2" :disabled="creating" @click="creationStep = 1">上一步</n-button>
          <n-button v-else text type="primary" :disabled="creating" @click="showAdvanced = !showAdvanced">
            <template #icon>
              <n-icon><component :is="showAdvanced ? ChevronUp : ChevronDown" /></n-icon>
            </template>
            {{ showAdvanced ? '收起高级' : '高级（自定义章数/每章字数）' }}
          </n-button>
          <n-button
            v-if="creationStep === 1" type="primary" :disabled="!newBook.premise.trim()" @click="creationStep = 2"
          >下一步 · 类型与设定</n-button>
          <n-button v-else type="primary"
            :loading="creating"
            :disabled="!newBook.premise.trim() || !newBook.genre.trim() || !newBook.worldPreset.trim() || !newBook.storyStructure.trim() || !newBook.pacingControl.trim() || !newBook.writingStyle.trim() || !newBook.specialRequirements.trim()"
            @click="handleCreate"
          >
            <template #icon>
              <n-icon><Plus /></n-icon>
            </template>
            创建并进入引导
          </n-button>
        </div>
      </template>
    </n-modal>

    <!-- 删除确认（书架卡片/目录弹层触发，支持单本与批量） -->
    <n-modal
      v-model:show="showDeleteConfirm"
      preset="dialog"
      :mask-closable="!deleting" :close-on-esc="!deleting" :closable="!deleting"
      type="error"
      :title="`删除书目${pendingDeleteBooks.length > 1 ? `（${pendingDeleteBooks.length} 本）` : ''}`"
    >
      <template #default>
        <template v-if="pendingDeleteBooks.length === 1">
          将删除 <strong>《{{ pendingDeleteBooks[0].title }}》</strong> 及本地全部章节与设定，此操作不可恢复。
        </template>
        <template v-else>
          将删除 <strong>{{ pendingDeleteBooks.length }}</strong> 本书（{{
            pendingDeleteBooks.slice(0, 3).map(b => `《${b.title}》`).join('、')
          }}<template v-if="pendingDeleteBooks.length > 3">等</template>）及各自全部章节与设定，此操作不可恢复。
        </template>
      </template>
      <template #action>
        <n-space>
          <n-button :disabled="deleting" @click="showDeleteConfirm = false">取消</n-button>
          <n-button type="error" :loading="deleting" @click="confirmDeleteBooks">确认删除</n-button>
        </n-space>
      </template>
    </n-modal>

    <!-- 新书向导：仅挂载一次且 show 恒为 true，避免「先关再开」的双过渡（原 newNovelId + showSetupGuide 分步更新导致） -->
    <NovelSetupGuide
      v-if="setupWizard"
      :key="setupWizard.novelId"
      :novel-id="setupWizard.novelId"
      :target-chapters="setupWizard.targetChapters"
      :show="true"
      @update:show="(open) => { if (!open) setupWizard = null }"
      @complete="handleSetupComplete"
      @skip="handleSetupComplete"
    />

  </div>
</template>

<script setup lang="ts">
import { defineAsyncComponent, ref, onUnmounted, onMounted, computed, nextTick, watch } from 'vue'
import { suggestedBookTitle } from '@/domain/bookTitle'
import { useRouter } from 'vue-router'
import { useMessage, NIcon, NSpin } from 'naive-ui'
import { novelApi, type NovelDTO } from '../api/novel'
import { isWizardCompleted } from '@/utils/wizardStageCache'
import StatsSidebar from '@/components/stats/StatsSidebar.vue'
import type { DeckBookItem } from '@/components/home/ProjectDeck.vue'
import { Bookmark, Search, Library, Plus, Trash, Checklist, Quill, CircleAlert, Refresh, Rows, ArrowRight,
  Atlas, Mountain, Pilot, ThreadLoop, Helm, ChevronDown, ChevronUp } from '@/components/icons'
import { lastManuscript } from '@/domain/readingPosition'
import { parseGenreWorldFromPremise } from '@/utils/premisePresets'
import { useStatsStore } from '@/stores/statsStore'
import { storageKeys } from '@/config/storageKeys'
import { readStorageString, writeStorageString } from '@/utils/storage'
import { formatApiError } from '@/utils/apiError'
import {
  NOVEL_LENGTH_TIER_OPTIONS,
  getNovelStageLabel,
  type NovelLengthTier,
} from '@/domain/novel'

const MarketTaxonomyPicker = defineAsyncComponent(
  () => import('@/components/taxonomy/MarketTaxonomyPicker.vue'),
)
const NovelSetupGuide = defineAsyncComponent(
  () => import('@/components/onboarding/NovelSetupGuide.vue'),
)

const ProjectDeck = defineAsyncComponent(() => import('@/components/home/ProjectDeck.vue'))
const covers = [Quill, Mountain, Helm, Atlas, Pilot, ThreadLoop] as const
interface BookListItem extends DeckBookItem {
  tone: number
  resume: number | null
  needsSetup: boolean
}

const main = ref<HTMLElement>()
const search = ref<HTMLInputElement>()
const recent = lastManuscript()
const stage = ref('')
const mode = ref<'deck' | 'list'>(readStorageString(storageKeys.libraryMode) === 'list' ? 'list' : 'deck')
const managing = ref(false)
const showShelf = computed(() => mode.value === 'deck' && !managing.value && books.value.length > 0)
const selected = ref<string[]>([])
const loadError = ref('')
const creationStep = ref(1)
const featured = computed(() => books.value.find(b => b.slug === recent?.slug) ?? books.value[0])
const totals = computed(() => books.value.reduce((total, b) => ({
  chapters: total.chapters + (b.chapter_count ?? 0), words: total.words + (b.word_count ?? 0),
}), { chapters: 0, words: 0 }))

const stages = computed(() => {
  const counts = new Map<string, number>()
  for (const book of books.value) counts.set(book.stage, (counts.get(book.stage) ?? 0) + 1)
  return [
    { value: '', name: '全部作品', count: books.value.length },
    ...Array.from(counts, ([value, count]) => ({ value, count, name: getNovelStageLabel(value) })),
  ]
})

function coverIndex(slug: string) {
  let hash = 0
  for (const char of slug) hash = (Math.imul(31, hash) + char.charCodeAt(0)) >>> 0
  return hash % covers.length
}

function formatWords(book: BookListItem) {
  return (book.word_count ?? 0).toLocaleString('zh-CN')
}

function actionFor(book: BookListItem) {
  if (book.needsSetup) return '继续设定'
  return book.resume ? `继续写第 ${book.resume} 章` : '进入工作台'
}

function clearFilters() {
  searchQuery.value = ''
  stage.value = ''
}

function resetLibrary() {
  clearFilters()
  managing.value = false
  main.value?.scrollTo({ top: 0 })
}

function focusSearch(e: KeyboardEvent) {
  if (!(e.metaKey || e.ctrlKey) || e.key.toLowerCase() !== 'k' || document.querySelector('[role="dialog"]')) return
  e.preventDefault()
  search.value?.focus()
  search.value?.select()
}

function selectBook(slug: string) {
  selected.value = selected.value.includes(slug) ? selected.value.filter(s => s !== slug) : [...selected.value, slug]
}

function toggleAll() {
  selected.value = allSelected.value ? [] : filteredBooks.value.map(book => book.slug)
}

const router = useRouter()
const message = useMessage()
const statsStore = useStatsStore()


const createInputRef = ref<any>(null)
const showAdvanced = ref(false)
const creating = ref(false)
const loading = ref(false)

const books = ref<BookListItem[]>([])
const searchQuery = ref('')
const deletingSlug = ref<string | null>(null)
/** 删除中（批量删除时确认按钮转圈） */
const deleting = ref(false)
/** 删除确认弹层（书架卡片/目录弹层触发） */
const showDeleteConfirm = ref(false)
const pendingDeleteBooks = ref<BookListItem[]>([])
/** 新建书目弹层开关：大表单已从主页搬进对话框，主页保持一屏 */
const createModalOpen = ref(false)
/** 有值时挂载向导；与 show 分离，挂载后始终 :show="true"，避免 Modal 先 false 再 true 闪烁 */
const setupWizard = ref<{ novelId: string; targetChapters: number } | null>(null)

const PREMISE_MAX_LEN = 2000

const newBook = ref({
  title: '',
  premise: '',
  genre: '',
  worldPreset: '',
  storyStructure: '',
  pacingControl: '',
  writingStyle: '',
  specialRequirements: '',
  chapters: 100,  // 默认 100 章
  words: 2500,
})

/** V1 目标篇幅档（与高级自定义二选一） */
const lengthTier = ref<NovelLengthTier>('standard')
const lengthTierOptions = NOVEL_LENGTH_TIER_OPTIONS

const proposedTitle = computed(() => newBook.value.title.trim() || suggestedBookTitle(newBook.value.premise))

const filteredBooks = computed(() => {
  const query = searchQuery.value.trim().toLowerCase()
  return books.value.filter(b => (!stage.value || b.stage === stage.value)
    && (!query || b.title.toLowerCase().includes(query) || b.genre.toLowerCase().includes(query)))
})
const allSelected = computed(() => selected.value.length === filteredBooks.value.length)
const selectedSet = computed(() => new Set(selected.value))
watch([filteredBooks, managing], () => { selected.value = [] })
watch(stages, options => {
  if (!options.some(option => option.value === stage.value)) stage.value = ''
})
watch(mode, value => writeStorageString(storageKeys.libraryMode, value))

const fetchBooks = async () => {
  if (loading.value || deleting.value) return
  loading.value = true
  loadError.value = ''
  try {
    const novels = await novelApi.listNovels()
    books.value = novels.map((novel: NovelDTO) => {
      const fromPrefix = parseGenreWorldFromPremise(novel.premise || '').genre
      const g = novel.locked_genre?.trim() || fromPrefix || ''
      return {
        slug: novel.id,
        tone: coverIndex(novel.id),
        // 缓存可能随设备或浏览器变化。已有正文时不再强制经过新书向导。
        needsSetup: !isWizardCompleted(novel.id) && !novel.total_word_count
          && !novel.chapters?.some(ch => ch.word_count > 0 || ch.content?.trim()),
        resume: recent?.slug === novel.id && recent.chapter && novel.chapters?.some(ch => ch.number === recent.chapter)
          ? recent.chapter : null,
        title: novel.title,
        stage: novel.stage,
        stage_label: getNovelStageLabel(novel.stage),
        genre: g,
        premise: (novel.premise || '').trim(),
        chapter_count: novel.chapters?.length || 0,
        target_chapters: novel.target_chapters || 0,
        word_count: novel.total_word_count,
      }
    })
  } catch (error) {
    loadError.value = formatApiError(error, '作品读取失败，请检查服务连接后重试')
  } finally {
    loading.value = false
  }
}

const handleCreate = async () => {
  if (!newBook.value.premise.trim()) {
    message.warning('请输入核心梗概')
    return
  }
  if (!newBook.value.genre.trim()) {
    message.warning('请在「市场分区」中选定大类与主题')
    return
  }
  if (!newBook.value.worldPreset.trim()) {
    message.warning('请填写或确认世界观基调')
    return
  }
  if (!newBook.value.storyStructure.trim() || !newBook.value.pacingControl.trim() || !newBook.value.writingStyle.trim() || !newBook.value.specialRequirements.trim()) {
    message.warning('请补全四项写作规则')
    return
  }

  creating.value = true
  try {
    const title = proposedTitle.value
    const novelId = `novel-${Date.now()}`

    const base = {
      novel_id: novelId,
      title: title,
      author: '作者',
      premise: newBook.value.premise.trim(),
      genre: newBook.value.genre,
      world_preset: newBook.value.worldPreset,
      story_structure: newBook.value.storyStructure,
      pacing_control: newBook.value.pacingControl,
      writing_style: newBook.value.writingStyle,
      special_requirements: newBook.value.specialRequirements,
    }
    const result = await novelApi.createNovel(
      showAdvanced.value
        ? {
            ...base,
            target_chapters: newBook.value.chapters || 100,
            target_words_per_chapter: newBook.value.words || 2500,
          }
        : {
            ...base,
            length_tier: lengthTier.value,
            target_chapters: 0,
          }
    )
    message.success('创建成功')
    // 成功即关弹层，后续 setupWizard 弹层接管流程
    createModalOpen.value = false
    void fetchBooks()

    setupWizard.value = {
      novelId: result.id,
      targetChapters: result.target_chapters,
    }
  } catch (error: unknown) {
    message.error(formatApiError(error, '创建失败'))
  } finally {
    creating.value = false
  }
}

const handleSetupComplete = () => {
  const id = setupWizard.value?.novelId
  setupWizard.value = null
  if (id) router.push(`/book/${id}/workbench`)
}

const navigateToBook = (novelId: string) => {
  const book = books.value.find(b => b.slug === novelId)
  if (!book) return
  if (book.needsSetup) {
    setupWizard.value = { novelId, targetChapters: book.target_chapters || 100 }
    return
  }
  const chapter = book.resume
  void router.push({ name: 'Workbench', params: { slug: novelId }, query: chapter ? { chapter } : {} })
}

/** 删除入口（书架卡片单本 / 目录弹层单本或批量）：先弹确认框 */
const requestDeleteBooks = (slugs: string[]) => {
  const unique = new Set(slugs.filter(Boolean))
  pendingDeleteBooks.value = books.value.filter(b => unique.has(b.slug))
  if (!pendingDeleteBooks.value.length) return
  showDeleteConfirm.value = true
}

const confirmDeleteBooks = async () => {
  if (!pendingDeleteBooks.value.length) return
  const pendingSlugs = new Set(pendingDeleteBooks.value.map(b => b.slug))
  deleting.value = true
  // 1. 逐本串行删除：后端无批量接口；失败不中断，最后统一报数
  let successCount = 0
  let failCount = 0
  const failed: BookListItem[] = []
  for (const book of pendingDeleteBooks.value) {
    deletingSlug.value = book.slug
    try {
      await novelApi.deleteNovel(book.slug)
      successCount += 1
    } catch {
      failCount += 1
      failed.push(book)
    }
  }
  // 2. 本地列表只移走删成功的；失败的留在架上（防止误清整个书架）
  const failedSlugs = new Set(failed.map(b => b.slug))
  if (successCount) {
    books.value = books.value.filter(
      b => failedSlugs.has(b.slug) || !pendingSlugs.has(b.slug)
    )
    void statsStore.loadGlobalStats(true).catch(() => {})
    managing.value = false
  }
  deletingSlug.value = null
  pendingDeleteBooks.value = []
  showDeleteConfirm.value = false
  if (successCount) message.success(`已删除 ${successCount} 本书`)
  if (failCount) message.warning(`${failCount} 本书删除失败`)
  deleting.value = false
}

/** 打开新建书目弹层（侧边栏/空态/区头按钮共用入口） */
const openCreateModal = () => {
  creationStep.value = 1
  createModalOpen.value = true
}

// 弹层打开后聚焦梗概输入框，保留原直达手感
watch(createModalOpen, (open) => {
  if (!open) return
  nextTick(() => {
    createInputRef.value?.focus()
  })
})

onMounted(() => {
  void fetchBooks()
  window.addEventListener('keydown', focusSearch)
})
onUnmounted(() => window.removeEventListener('keydown', focusSearch))
</script>

<style scoped>
.title-preview { display: flex; align-items: center; gap: 12px; color: var(--app-text-secondary); }
.title-preview span { overflow-wrap: anywhere; }

.library-shell { height: 100dvh; display: flex; overflow: hidden; background: var(--app-page-bg) }
.library-scroll { min-width: 0; flex: 1; overflow: auto }
.library-content { padding: clamp(22px, 3.5vh, 48px) var(--pp-gutter) 60px; max-width: 1580px; margin: auto }
.library-header, .shelf-toolbar, .tools, .filters, .eyebrow, .read-error { display: flex; align-items: center; gap: 12px }
.library-header, .shelf-toolbar { justify-content: space-between; flex-wrap: wrap }
.library-header { margin-bottom: 24px }
.library-header h1 { font: var(--type-page); letter-spacing: var(--tracking-title) }
.library-search { width: clamp(210px,22vw,320px); display: flex; align-items: center; gap: 9px; padding: 0 11px; background: var(--app-surface); border: 1px solid var(--app-border); border-radius: 9px; min-height: 38px; color: var(--app-text-muted) }
.library-search:focus-within { border-color: var(--color-brand); box-shadow: 0 0 0 3px var(--color-brand-light) }
.library-search input { border: 0; background: transparent; color: var(--app-text-primary); min-width: 0; flex: 1; outline: 0; font-size: var(--font-size-label) }
.library-search input::placeholder { color: var(--app-text-muted) }
kbd { font: var(--type-caption); border-radius: 4px; border: 1px solid var(--app-border); padding: 1px 5px; white-space: nowrap }
.flight {
  position: relative; isolation: isolate; overflow: hidden; border-radius: 16px;
  min-height: clamp(226px, 19vw, 300px); display: flex; flex-direction: column;
  align-items: flex-start; justify-content: center; padding: 26px clamp(24px,3.5vw,58px);
  background: #eaf5ff; box-shadow: inset 0 0 0 1px var(--app-divider); color: #142c4c;
}
.flight::before { content: ''; position: absolute; z-index:-1; inset:0; background: linear-gradient(90deg,#e9f4fe 0%,rgba(233,244,254,.88) 24%,transparent 60%), url('/images/home/flight.webp') center 52% / cover no-repeat }
.dark .flight { background: var(--app-surface); color: var(--app-text-primary) }
.dark .flight::before { opacity: .78; background-image: linear-gradient(90deg,var(--app-surface) 4%,var(--app-surface) 30%, transparent 79%),url('/images/home/flight.webp'); filter: brightness(.84) }
[data-theme="anchor"] .flight::before { filter: sepia(.85) brightness(.76) }
.flight h2 { font: var(--type-display); letter-spacing: var(--tracking-title); text-wrap: balance; max-width: 56%; margin: 11px 0 7px; overflow-wrap:anywhere; display: -webkit-box; -webkit-line-clamp:2; -webkit-box-orient: vertical; overflow: hidden }
.eyebrow { gap: 6px; color: var(--color-brand); font-size: var(--font-size-label); font-weight: var(--font-weight-strong) }
.metadata { font-size: var(--font-size-label); color: var(--app-text-secondary); max-width: 57% }
.flight .primary { margin-top: 22px }
.first { min-height: clamp(295px,30vw,400px) }
.shelf-toolbar { margin: 29px 0 17px }
.shelf-toolbar .tools { gap: 6px; flex-wrap: wrap }
.filters { gap: 20px; flex-wrap: wrap }
.filters button { background: none; color: var(--app-text-muted); border: none; font: inherit; cursor: pointer; min-height: 34px; border-bottom: 2px solid transparent; display: flex; align-items:center; gap: 7px }
.filters button[aria-pressed=true] { color: var(--color-brand); border-color: currentColor; font-weight: var(--font-weight-strong) }
.filters small { background: var(--app-divider); padding: 1px 6px; border-radius: 6px; font-size: var(--font-size-caption) }
.filters [aria-pressed=true] small { background: var(--color-brand-light) }
.works { list-style: none; border: 1px solid var(--app-border); border-radius: 14px; overflow: hidden; background: var(--app-surface) }
.works li { display:flex; align-items: center; padding:0 18px; gap:14px; content-visibility:auto; contain-intrinsic-size:auto 96px }
.works li + li { border-top:1px solid var(--app-divider) }
.works li:hover, .works li:focus-within { background:var(--app-surface-subtle) }
.works li.checked { background: var(--pp-selected) }
.works input { width:17px; height:17px; accent-color:var(--color-brand) }
.work { min-width:0; flex:1; text-align:left; display:flex; gap:clamp(12px,1.6vw,28px); align-items:center; cursor:pointer; border:none; background:none; color:var(--app-text-secondary); font-size:var(--font-size-label); padding:17px 6px; font-variant-numeric:tabular-nums }
.work:focus-visible { outline-offset:-3px }
.work-info { display:grid; gap:6px; min-width:0; flex:1 }
.work-info strong { font:var(--type-section); color:var(--app-text-primary); overflow-wrap:anywhere }
.work:hover strong { color:var(--color-brand) }
.work small { color:var(--app-text-muted); font-size:var(--font-size-label) }
.cover { --tone:#2569ad; flex:none; display:grid; place-items:center; height:61px; width:45px; color:white; border-radius:3px 6px 6px 3px; border-left:4px solid #172b4838; background: linear-gradient(140deg,#fff3,transparent 65%),var(--tone); box-shadow:inset 1px 0 #fff5,0 2px 4px #101f3226 }
.cover[data-tone="1"] { --tone:#297974 }
.cover[data-tone="2"] { --tone:#ab623d }
.cover[data-tone="3"] { --tone:#5163a4 }
.cover[data-tone="4"] { --tone:#246686 }
.cover[data-tone="5"] { --tone:#975566 }
.stage { border-radius:6px; padding:3px 9px; font-size:var(--font-size-caption); color:var(--color-brand); background:var(--color-brand-light) }
.stage:is([data-stage*="review"],[data-stage*="audit"]) { color:var(--pp-warm); background:var(--color-warning-dim) }
.stage:is([data-stage*="writ"],[data-stage*="complete"]) { color:var(--pp-success); background:var(--color-success-dim) }
.progress { width:14%; display:grid; gap:7px }
progress { height:4px; border:none; width:100%; border-radius:4px; overflow:hidden }
progress::-webkit-progress-bar { background:var(--app-divider) }
progress::-webkit-progress-value { background:var(--color-brand) }
.words { width:15%; text-align:right }
.forward { color:var(--color-brand) }
.remove { font-size:var(--font-size-section); color:var(--app-text-muted) }
.library-state { display:grid; justify-items:center; gap:14px; padding:72px 10px; color:var(--app-text-muted) }
.read-error { background:var(--color-warning-dim); padding:12px 18px; margin:12px 0; border-radius:10px; flex-wrap:wrap }
.read-error span { flex:1; overflow-wrap:anywhere }
/* 短屏优先留足整本书及切换按钮的空间。 */
.with-shelf { padding-block: clamp(15px, 3vh, 36px) 14px }
.with-shelf .flight { min-height: clamp(178px, 26vh, 300px); padding-block: 18px }
.with-shelf .shelf-toolbar { margin-block: 20px 12px }
@media(max-height:810px) and (min-width:721px) {
  .with-shelf { padding-block: 14px 6px }
  .with-shelf .library-header { margin-bottom: 14px }
  .with-shelf .flight { min-height: 162px; padding-block: 12px }
  .with-shelf .flight h2 { margin-block: 3px; font-size: var(--font-size-page); -webkit-line-clamp: 1 }
  .with-shelf .flight .primary { margin-top: 10px }
  .with-shelf .shelf-toolbar { margin-block: 14px 8px }
}
@media(max-width:1050px) { .words { width:auto } .work { gap:12px } .forward { display:none } .filters { gap:14px } }
@media(max-width:720px) {
  .library-content { padding-inline:14px }
  .tools { flex-wrap:wrap }
  .library-search { width:184px }
  .flight { padding:20px; min-height:215px }
  .flight::before { background-position: 62% 50%; opacity:.62 }
  .flight h2,.metadata { max-width:86% }
  .progress,.cover,.words { display:none }
  .works li { padding-inline:10px; gap:6px }
}

.create-title-wrap {
  display: flex;
  align-items: center;
  gap: 10px;
}

.create-icon {
  color: var(--color-gold);
}

.create-title {
  margin: 0;
  font-size: var(--font-size-title);
  font-weight: var(--font-weight-strong);
}

/* 新建书目弹层（表单从主页搬入，主页保持一屏） */
.create-modal {
  border-radius: 16px;
  box-shadow: 0 8px 32px rgba(15, 23, 42, 0.12);
}

.create-modal-body {
  max-height: min(64vh, 660px);
  overflow-y: auto;
  padding-right: 4px;
}

.create-modal-footer {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
}

.create-modal-footer .n-button--medium-type-primary {
  margin-left: auto;
}

/* 区头「新建书目」主按钮：与搜索框同行 */
.new-book-btn {
  flex-shrink: 0;
}

.premise-input :deep(textarea) {
  font-size: var(--font-size-section);
  line-height: var(--line-height-body);
}

.taxonomy-block {
  margin-top: 4px;
  padding: 14px 16px;
  border-radius: 12px;
  background: rgba(15, 23, 42, 0.02);
  border: 1px solid var(--app-border);
}
.taxonomy-block-head {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-bottom: 12px;
}
.taxonomy-block-title {
  font-size: var(--font-size-label);
  font-weight: var(--font-weight-strong);
  color: var(--app-text-primary);
  letter-spacing: var(--tracking-label);
}
.taxonomy-block-sub {
  font-size: var(--font-size-label);
  color: var(--app-text-muted);
  line-height: var(--line-height-title);
}

.length-tier-block {
  margin-top: 8px;
  padding: 4px 0 4px;
}

.length-tier-label {
  font-size: var(--font-size-label);
  color: var(--app-text-secondary);
  margin-bottom: 10px;
}

.length-tier-space {
  width: 100%;
}

.length-tier-group :deep(.n-radio) {
  align-items: flex-start;
}

.length-tier-radio {
  flex: 1 1 200px;
  min-width: min(200px, 100%);
}

.length-tier-option-inner {
  display: flex;
  flex-direction: column;
  gap: 4px;
  align-items: flex-start;
  max-width: 280px;
}

.length-tier-title {
  font-weight: var(--font-weight-strong);
  line-height: var(--line-height-title);
}

.length-tier-hint {
  font-size: var(--font-size-label);
  color: var(--app-text-muted);
  line-height: var(--line-height-title);
}

.advanced-settings {
  padding: 16px;
  background: rgba(37, 99, 235, 0.04);
  border-radius: 12px;
  border: 1px solid rgba(37, 99, 235, 0.1);
}

.w-full {
  width: 100%;
}

</style>

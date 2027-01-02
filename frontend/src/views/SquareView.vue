<template>
  <div class="square-view">
    <!-- 顶栏：返回 + 标题 + 云端源 + 会话 -->
    <header class="square-topbar">
      <button type="button" class="square-back" aria-label="返回首页" @click="goHome">
        <PpBack />
        <span>书架</span>
      </button>

      <div class="square-title-block">
        <h1 class="square-title">社区工坊</h1>
        <span class="square-origin">{{ activeTab === 'trial' ? '离线样书 · 本地试用' : session?.origin || '社区资源' }}</span>
      </div>

      <router-link class="pp-button" to="/play"><DramaMask />入戏</router-link>
      <router-link class="pp-button" to="/tools"><Prompt />我的工具</router-link>
      <div v-if="activeTab !== 'trial'" class="square-session">
        <template v-if="session?.logged_in">
          <span class="session-chip is-on" :title="session.username">
            <span class="session-dot" />
            {{ session.display_name || session.username }}
          </span>
          <button type="button" class="session-btn" @click="handleLogout">退出</button>
        </template>
        <template v-else>
          <button type="button" class="session-btn is-login" :disabled="!session?.origin" @click="showLogin = true">登录云端</button>
        </template>
        <button type="button" class="session-btn" :disabled="refreshing" @click="refreshAll">
          {{ refreshing ? '刷新中…' : '刷新' }}
        </button>
      </div>
    </header>

    <p v-if="activeTab !== 'trial' && (sessionError || session?.notice)" class="session-notice" role="status">
      {{ sessionError || session?.notice }}
    </p>

    <!-- Tab 切换 -->
    <nav class="square-tabs" role="tablist" aria-label="工坊分类">
      <button
        v-for="tab in TABS"
        :key="tab.key"
        type="button"
        role="tab"
        class="square-tab"
        :class="{ 'is-active': activeTab === tab.key }"
        :aria-selected="activeTab === tab.key"
        @click="onTabChange(tab.key)"
      >
        {{ tab.label }}
        <span v-if="tab.key === 'official' && official.assets.length" class="tab-count">{{ official.assets.length }}{{ official.nextCursor ? '+' : '' }}</span>
        <span v-else-if="tab.key === 'community' && community.assets.length" class="tab-count">{{ community.assets.length }}{{ community.nextCursor ? '+' : '' }}</span>
      </button>
    </nav>

    <!-- 主内容区 -->
    <main class="square-body">
      <WorkshopTrial v-show="activeTab === 'trial'" />
      <StateBlock
        v-if="activeTab !== 'trial' && suspendedError"
        :error="suspendedError"
        @retry="refreshAll"
      />
      <!-- 官方资源 -->
      <section v-else-if="activeTab === 'official'" class="tab-panel" :aria-busy="official.loading">
        <div class="filter-row">
          <select v-model="official.use" aria-label="资源用途" class="resource-use" @change="loadOfficial(true)">
            <option value="">全部用途</option>
            <option v-for="(label, key) in settingLabels" :key="key" :value="key">{{ label }}</option>
            <option value="writing_style">正文文风</option>
          </select>
          <div class="genre-chips" role="group" aria-label="题材">
            <button
              type="button"
              class="genre-chip"
              :class="{ 'is-active': !official.genre }"
              @click="selectGenre('')"
            >全部题材</button>
            <button
              v-for="g in genres"
              :key="g.slug"
              type="button"
              class="genre-chip"
              :class="{ 'is-active': official.genre === g.slug }"
              :style="{ '--chip-accent': g.accent }"
              @click="selectGenre(g.slug)"
            >
              {{ g.label }}
            </button>
          </div>
          <div class="search-box">
            <PpSearch class="search-icon" />
            <input
              v-model="officialQuery"
              type="text"
              placeholder="搜索模板、题材或情节…"
              @keydown.enter="loadOfficial(true)"
            />
          </div>
        </div>

        <StateBlock
          v-if="official.error"
          :error="official.error"
          @login="showLogin = true"
          @retry="loadOfficial(true)"
        />
        <div v-else-if="official.loading && !official.assets.length" class="cards-grid">
          <div v-for="n in 6" :key="n" class="card-skeleton" />
        </div>
        <div v-else-if="!official.assets.length" class="empty-block">
          <p>没有匹配的资源，请调整用途、题材或关键词。</p>
        </div>
        <template v-else>
          <div class="cards-grid">
            <button
              v-for="asset in official.assets"
              :key="asset.id"
              type="button"
              class="asset-card"
              @click="openOfficialDetail(asset)"
            >
              <div class="card-zone" :style="{ '--zone-accent': zoneAccent(asset) }">
                <span>{{ asset.zone_label || '官方资源' }}</span>
                <span v-if="slotLabel(asset)" class="zone-slot">{{ slotLabel(asset) }}</span>
              </div>
              <h3 class="card-title">{{ asset.title }}</h3>
              <p class="card-summary">{{ asset.summary }}</p>
              <div v-if="asset.hook_tags?.length" class="card-tags">
                <span v-for="t in asset.hook_tags.slice(0, 3)" :key="t" class="card-tag">{{ t }}</span>
              </div>
              <div class="card-metrics">
                <span class="metric">{{ resourceAccessLabel(asset) }}</span>
                <span v-if="asset.metrics?.applied_novel_count" class="metric">
                  {{ asset.metrics.applied_novel_count }} 部作品使用
                </span>
              </div>
            </button>
          </div>
          <button
            v-if="official.nextCursor"
            type="button"
            class="load-more"
            :disabled="official.loading"
            @click="loadOfficial(false)"
          >{{ official.loading ? '加载中…' : '加载更多' }}</button>
        </template>
      </section>

      <!-- 社区共享 -->
      <section v-else-if="activeTab === 'community'" class="tab-panel" :aria-busy="community.loading">
        <div class="filter-row">
          <div class="sort-switch" role="tablist" aria-label="排序">
            <button
              v-for="s in COMMUNITY_SORTS"
              :key="s.key"
              type="button"
              class="sort-btn"
              :class="{ 'is-active': community.sort === s.key }"
              @click="selectCommunitySort(s.key)"
            >{{ s.label }}</button>
          </div>
          <div class="search-box">
            <PpSearch class="search-icon" />
            <input
              v-model="communityQuery"
              type="text"
              placeholder="搜索社区分享…"
              @keydown.enter="loadCommunity()"
            />
          </div>
        </div>

        <StateBlock
          v-if="community.error"
          :error="community.error"
          @login="showLogin = true"
          @retry="loadCommunity()"
        />
        <div v-else-if="community.loading && !community.assets.length" class="cards-grid">
          <div v-for="n in 4" :key="n" class="card-skeleton" />
        </div>
        <div v-else-if="!community.assets.length" class="empty-block">
          <p>{{ submittedCommunityQuery ? '没有找到相关作品' : '当前没有可查看的公开模板。' }}</p>
          <button v-if="submittedCommunityQuery" class="pp-button" @click="communityQuery = ''; loadCommunity()">清空搜索</button>
          <template v-else>
            <p>投稿审核通过后会显示在这里。你也可以先从官方资源开始。</p>
            <button class="pp-button" @click="onTabChange('official')">浏览官方资源</button>
            <button class="pp-button" @click="loadCommunity()">刷新社区</button>
          </template>
        </div>
        <div v-else class="cards-grid">
          <button
            v-for="item in community.assets"
            :key="item.id"
            type="button"
            class="asset-card community"
            @click="openCommunityDetail(item)"
          >
            <div class="community-head">
              <span class="author-avatar" :style="{ background: avatarColor(item) }">
                {{ authorInitial(item) }}
              </span>
              <span class="author-name">{{ item.author?.pen_name || item.author?.display_name || '匿名作者' }}</span>
              <span v-if="item.author?.grade_label" class="author-grade">{{ item.author.grade_label }}</span>
              <span v-if="visibilityLabel(item)" class="community-visibility">{{ visibilityLabel(item) }}</span>
            </div>
            <h3 class="card-title">{{ item.asset?.title || item.title || '未命名模板' }}</h3>
            <p class="card-summary">{{ item.asset?.summary || item.summary || item.safe_sample }}</p>
            <div class="card-metrics">
              <span class="metric">喜欢 {{ item.counters?.like ?? 0 }}</span>
              <span class="metric">批注 {{ item.counters?.comment ?? 0 }}</span>
              <span class="metric">试用 {{ item.counters?.trial ?? 0 }}</span>
              <span class="metric time">{{ publishTimeLabel(item) }}</span>
            </div>
          </button>
        </div>
        <button v-if="community.nextCursor && !community.error" class="load-more" :disabled="community.loading"
          @click="loadCommunity(false)">{{ community.loading ? '加载中…' : '加载更多' }}</button>
      </section>

      <!-- 热榜小说 -->
      <section v-else-if="activeTab === 'hot'" class="tab-panel">
        <div class="filter-row">
          <div class="genre-chips">
            <button
              type="button"
              class="genre-chip"
              :class="{ 'is-active': !hot.source }"
              @click="selectHotSource('')"
            >全部来源</button>
            <button
              v-for="s in hotSources"
              :key="s"
              type="button"
              class="genre-chip"
              :class="{ 'is-active': hot.source === s }"
              @click="selectHotSource(s)"
            >{{ s }}</button>
          </div>
        </div>

        <StateBlock v-if="hot.error" :error="hot.error" :show-login="true" @retry="loadHot()" @login="showLogin = true" />
        <div v-else-if="hot.loading" class="rank-skeleton">
          <div v-for="n in 8" :key="n" class="rank-item rank-item--skeleton" />
        </div>
        <template v-else>
          <div v-if="hotTerms.length" class="hot-terms">
            <span class="terms-label">热词</span>
            <span v-for="t in hotTerms.slice(0, 12)" :key="t.term" class="hot-term">{{ t.term }}</span>
          </div>
          <ol class="rank-list">
            <li
              v-for="(item, idx) in hotItems"
              :key="`${item.source_key}-${item.rank}-${item.title}`"
              class="rank-item"
              :class="{ 'is-top': idx < 3 }"
            >
              <span class="rank-no" :class="`rank-no-${Math.min(idx + 1, 10)}`">{{ idx + 1 }}</span>
              <div class="rank-main">
                <div class="rank-title-row">
                  <span class="rank-title">{{ item.title }}</span>
                  <span v-if="item.author" class="rank-author">{{ item.author }}</span>
                </div>
                <p v-if="item.intro" class="rank-intro">{{ item.intro }}</p>
              </div>
              <div class="rank-side">
                <span class="rank-source">{{ item.source_label }}</span>
                <div v-if="item.tags?.length" class="rank-tags">
                  <span v-for="t in item.tags.slice(0, 2)" :key="t" class="rank-tag">{{ t }}</span>
                </div>
              </div>
            </li>
          </ol>
        </template>
      </section>
    </main>

    <!-- 官方资源详情抽屉 -->
    <n-drawer
      :show="detail.show && detail.kind === 'official'"
      :width="480"
      placement="right"
      :mask-closable="true"
      :close-on-esc="true"
      @update:show="(v: boolean) => detail.show = v"
    >
      <n-drawer-content closable :title="detail.asset?.title || '资源详情'">
        <div v-if="detail.asset" class="detail-body">
          <div class="detail-chips">
            <span v-if="detail.asset.zone_label" class="detail-chip zone">{{ detail.asset.zone_label }}</span>
            <span v-for="g in detail.asset.genre_tags ?? []" :key="g" class="detail-chip">{{ g }}</span>
          </div>
          <p class="detail-summary">{{ detail.asset.summary }}</p>

          <div v-if="detail.asset.variables?.length" class="detail-section">
            <h4>变量（{{ detail.asset.variables.length }}）</h4>
            <div v-for="v in detail.asset.variables" :key="v.key" class="var-row">
              <code class="var-key">{{ v.key }}</code>
              <span class="var-label">{{ v.label }}</span>
              <span v-if="v.required" class="var-required">必填</span>
            </div>
          </div>

          <WorkshopAsset :key="detail.asset.id" :asset="detail.asset" />
          <div v-if="detail.asset.template_text" class="detail-section">
            <h4>模板</h4>
            <pre class="detail-pre">{{ detail.asset.template_text }}</pre>
          </div>
          <div v-if="detail.asset.sample_excerpt" class="detail-section">
            <h4>自证样章摘录</h4>
            <div class="detail-pre">{{ detail.asset.sample_excerpt }}</div>
          </div>

          <div v-if="detail.asset.metrics?.applied_novel_count" class="detail-section">
            <h4>文风使用情况</h4>
            <div class="detail-metrics">
              <div class="dm"><b>{{ detail.asset.metrics.applied_novel_count }}</b><span>应用作品数</span></div>
              <div class="dm"><b>{{ detail.asset.metrics.confirmed_novel_count ?? 0 }}</b><span>确认作品数</span></div>
            </div>
          </div>
        </div>
      </n-drawer-content>
    </n-drawer>

    <!-- 社区模板详情抽屉 -->
    <n-drawer
      :show="detail.show && detail.kind === 'community'"
      :width="480"
      placement="right"
      :mask-closable="true"
      :close-on-esc="true"
      @update:show="(v: boolean) => detail.show = v"
    >
      <n-drawer-content closable :title="communityDetailTitle">
        <div v-if="detail.community" class="detail-body">
          <div class="community-head detail-author">
            <span class="author-avatar" :style="{ background: avatarColor(detail.community) }">
              {{ authorInitial(detail.community) }}
            </span>
            <span class="author-name">{{ detail.community.author?.pen_name || detail.community.author?.display_name || '匿名作者' }}</span>
            <span v-if="detail.community.author?.grade_label" class="author-grade">{{ detail.community.author.grade_label }}</span>
          </div>
          <p class="detail-summary">{{ detail.community.asset?.summary || detail.community.summary }}</p>
          <WorkshopAsset v-if="detail.community.asset" :key="detail.community.id" :asset="detail.community.asset"
            :author="detail.community.author?.pen_name || detail.community.author?.display_name" />
          <div v-if="detail.community.asset?.template_text" class="detail-section">
            <h4>公开模板</h4>
            <pre class="detail-pre">{{ detail.community.asset.template_text }}</pre>
          </div>
          <div v-if="detail.community.safe_sample" class="detail-section">
            <h4>安全样例</h4>
            <div class="detail-pre">{{ detail.community.safe_sample }}</div>
          </div>
          <div v-if="detail.community.ai_disclosure" class="detail-section">
            <h4>AI 披露</h4>
            <p class="detail-summary">{{ detail.community.ai_disclosure }}</p>
          </div>
          <div class="detail-section">
            <h4>互动数据</h4>
            <div class="detail-metrics">
              <div class="dm"><b>{{ detail.community.counters?.view ?? 0 }}</b><span>浏览</span></div>
              <div class="dm"><b>{{ detail.community.counters?.save ?? 0 }}</b><span>收藏</span></div>
              <div class="dm"><b>{{ detail.community.counters?.trial ?? 0 }}</b><span>试用</span></div>
              <div class="dm"><b>{{ detail.community.counters?.comment ?? 0 }}</b><span>批注</span></div>
            </div>
          </div>
          <div class="detail-section">
            <template v-if="session?.logged_in">
              <button class="pp-button" :disabled="posting" @click="interact('save')">收藏到我的素材</button>
              <h4>社区评论</h4>
              <p v-for="item in comments" :key="item.id" class="detail-summary">
                <strong>{{ item.author_name }}</strong> · {{ item.body }}
              </p>
              <textarea v-model="commentText" maxlength="2000" rows="3" class="community-reply"
                placeholder="写下你的想法，评论审核通过后公开" aria-label="评论" />
              <button class="pp-button" :disabled="posting || !commentText.trim()" @click="interact('comment')">提交评论</button>
              <p v-if="interactionNotice" role="status">{{ interactionNotice }}</p>
            </template>
            <button v-else class="pp-button" @click="showLogin = true">登录后收藏或评论</button>
          </div>
        </div>
      </n-drawer-content>
    </n-drawer>

    <!-- 登录弹层 -->
    <n-modal
      v-model:show="showLogin"
      preset="dialog"
      :title="`登录 ${session?.origin}`"
      positive-text="登录"
      negative-text="取消"
      :loading="loginLoading"
      @positive-click="handleLogin"
    >
      <div class="login-form">
        <p class="login-hint">
          登录后会发送随机安装标识和所浏览的社区资源编号。只有点击收藏或提交评论才会发送相应操作。社区工坊不上传本地作品。刷新凭据由系统凭据库保管，不可用时仅在当前进程中保留登录。
        </p>
        <div class="login-field">
          <label>用户名</label>
          <input v-model="loginForm.username" type="text" autocomplete="username" placeholder="用户名" />
        </div>
        <div class="login-field">
          <label>密码</label>
          <input v-model="loginForm.password" type="password" autocomplete="current-password" placeholder="密码" @keydown.enter="handleLogin" />
        </div>
        <p v-if="loginError" class="login-error">{{ loginError }}</p>
      </div>
    </n-modal>
  </div>
</template>

<script setup lang="ts">
import WorkshopTrial from '@/components/square/WorkshopTrial.vue'
import WorkshopAsset from '@/components/square/WorkshopAsset.vue'
import { Back as PpBack, DramaMask, Prompt, Search as PpSearch } from '@/components/icons'
import { computed, onScopeDispose, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { NDrawer, NDrawerContent, NModal } from 'naive-ui'
import {
  CloudSquareError,
  fetchCloudSession,
  fetchHotNovels,
  fetchSquareAssets,
  settingLabels,
  type ResourceUse,
  fetchSquareCommunity,
  fetchSquareCommunityDetail,
  fetchCommunityComments,
  saveCommunityAsset,
  submitCommunityComment,
  type CommunityComment,
  fetchSquareGenres,
  loginCloudSession,
  logoutCloudSession,
  recordCommunityView,
  type CloudSessionStatus,
  type HotNovelItem,
  type HotNovelTerm,
  type SquareAsset,
  type SquareCommunityAsset,
  type SquareGenre,
} from '@/api/cloudSquare'
import StateBlock from '@/components/square/SquareStateBlock.vue'

type TabKey = 'trial' | 'official' | 'community' | 'hot'
type SortKey = 'hot' | 'recent' | 'discussed'

const TABS: Array<{ key: TabKey; label: string }> = [
  { key: 'trial', label: '样书试用' },
  { key: 'official', label: '官方资源' },
  { key: 'community', label: '社区共享' },
  { key: 'hot', label: '热榜小说' },
]
const COMMUNITY_SORTS: Array<{ key: SortKey; label: string }> = [
  { key: 'hot', label: '最热' },
  { key: 'recent', label: '最新' },
  { key: 'discussed', label: '最多讨论' },
]

const router = useRouter()

const activeTab = ref<TabKey>('trial')
const refreshing = ref(false)
const loadedTabs = new Set<TabKey>()

// 各列表独立加载。旧结果不能覆盖新选择或提前结束加载态。
const resetRequests: Array<() => void> = []
onScopeDispose(() => resetRequests.forEach(reset => reset()))

function useSquareRequest(state?: { loading: boolean; error: CloudSquareError | null }) {
  let pending: AbortController | undefined
  resetRequests.push(() => {
    pending?.abort()
    pending = undefined
    if (state) {
      state.loading = false
      state.error = null
    }
  })

  return async function run<T>(read: (signal: AbortSignal) => Promise<T>, apply: (data: T) => void) {
    pending?.abort()
    pending = new AbortController()
    const { signal } = pending
    if (state) {
      state.loading = true
      state.error = null
    }
    try {
      const data = await read(signal)
      if (!signal.aborted) apply(data)
    } catch (error) {
      if (!signal.aborted && error instanceof CloudSquareError && error.kind === 'auth') await loadSession()
      // 详情加载失败时保留卡片摘要。
      if (state && !signal.aborted) {
        state.error = error instanceof CloudSquareError ? error : new CloudSquareError('unknown', String(error))
      }
    } finally {
      if (!signal.aborted) {
        pending = undefined
        if (state) state.loading = false
      }
    }
  }
}

// ── 会话 ──
const session = ref<CloudSessionStatus | null>(null)
const readRevision = computed(() => session.value?.session_revision ?? '')
const sessionError = ref('')
const showLogin = ref(false)
const loginLoading = ref(false)
const loginError = ref('')
const loginForm = reactive({ username: '', password: '' })

async function loadSession(): Promise<void> {
  const previous = session.value
  try {
    const current = await fetchCloudSession()
    if (session.value !== previous) return
    session.value = current
    sessionError.value = ''
    if (previous && previous.session_revision !== current.session_revision) resetSessionContent()
  } catch {
    if (session.value === previous) sessionError.value = '社区连接不可用，请检查服务地址后刷新。'
  }
}

watch(showLogin, open => {
  if (!open) {
    loginForm.password = ''
    loginError.value = ''
  }
})

async function handleLogin(): Promise<boolean> {
  if (loginLoading.value || !session.value?.origin) return false
  if (!loginForm.username || !loginForm.password) {
    loginError.value = '请输入用户名和密码'
    return false
  }
  loginLoading.value = true
  loginError.value = ''
  try {
    session.value = await loginCloudSession(loginForm.username, loginForm.password)
    showLogin.value = false
    sessionError.value = ''
    resetSessionContent()
    return true
  } catch (e) {
    loginError.value = e instanceof Error ? e.message : '登录失败'
    return false
  } finally {
    loginLoading.value = false
  }
}

async function handleLogout(): Promise<void> {
  try {
    session.value = await logoutCloudSession()
    sessionError.value = ''
    resetSessionContent()
  } catch {
    sessionError.value = '退出未确认，请检查本地服务后重试。'
  }
}

// ── 题材（官方资源筛选轴） ──
const genres = ref<SquareGenre[]>([])

async function loadGenres(force = false): Promise<void> {
  try {
    genres.value = await fetchSquareGenres(force)
  } catch {
    genres.value = []
  }
}

// ── 官方资源 ──
const official = reactive<{
  assets: SquareAsset[]
  nextCursor: string
  loading: boolean
  error: CloudSquareError | null
  genre: string
  use: ResourceUse
}>({
  assets: [],
  nextCursor: '',
  loading: false,
  error: null,
  genre: '',
  use: '',
})
const officialQuery = ref('')
const requestOfficial = useSquareRequest(official)
let submittedQuery = ''

function loadOfficial(reset: boolean): Promise<void> {
  // 翻页沿用上次提交的搜索词，避免将输入框中的草稿和旧游标混用。
  if (reset) submittedQuery = officialQuery.value.trim()
  return requestOfficial(
    signal => fetchSquareAssets({
      q: submittedQuery,
      use: official.use,
      genre: official.genre || undefined,
      cursor: reset ? undefined : official.nextCursor || undefined,
    }, signal, readRevision.value),
    data => {
      official.assets = reset ? data.assets : [...official.assets, ...data.assets]
      official.nextCursor = data.next_cursor ?? ''
    },
  )
}

function selectGenre(slug: string): void {
  if (slug === official.genre && submittedQuery === officialQuery.value.trim() && !official.error) return
  official.genre = slug
  void loadOfficial(true)
}

// ── 社区共享 ──
const community = reactive<{
  assets: SquareCommunityAsset[]
  nextCursor: string
  loading: boolean
  error: CloudSquareError | null
  sort: SortKey
}>({
  assets: [],
  nextCursor: '',
  loading: false,
  error: null,
  sort: 'hot',
})
const communityQuery = ref('')
const requestCommunity = useSquareRequest(community)
let submittedCommunityQuery = ''

function loadCommunity(reset = true): Promise<void> {
  if (reset) submittedCommunityQuery = communityQuery.value.trim()
  return requestCommunity(
    signal => fetchSquareCommunity({
      q: submittedCommunityQuery, sort: community.sort,
      cursor: reset ? undefined : community.nextCursor || undefined,
    }, signal, readRevision.value),
    data => {
      community.assets = reset ? data.assets ?? [] : [...community.assets, ...data.assets]
      community.nextCursor = data.next_cursor ?? ''
    },
  )
}

function selectCommunitySort(sort: SortKey): void {
  if (sort === community.sort && submittedCommunityQuery === communityQuery.value.trim() && !community.error) return
  community.sort = sort
  void loadCommunity()
}

// ── 热榜 ──
const hot = reactive<{
  items: HotNovelItem[]
  terms: HotNovelTerm[]
  sources: string[]
  loading: boolean
  error: CloudSquareError | null
  source: string
}>({
  items: [],
  terms: [],
  sources: [],
  loading: false,
  error: null,
  source: '',
})

const hotItems = computed(() =>
  hot.source ? hot.items.filter(i => i.source_label === hot.source) : hot.items
)
const hotSources = computed(() => Array.from(new Set(hot.items.map(i => i.source_label))).slice(0, 10))
const hotTerms = computed(() => hot.terms)
const requestHot = useSquareRequest(hot)

function loadHot(): Promise<void> {
  return requestHot(signal => fetchHotNovels(signal, readRevision.value), feed => {
    // highlights 是全来源去重聚合榜；sources 里是各平台快照
    hot.items = feed.highlights ?? []
    hot.terms = feed.terms ?? []
    if (!hot.items.length) {
      const seen = new Set<string>()
      for (const s of feed.sources ?? []) {
        for (const item of s.items ?? []) {
          const key = `${item.source_key}-${item.title}`
          if (seen.has(key)) continue
          seen.add(key)
          hot.items.push(item)
        }
      }
    }
  })
}

function selectHotSource(label: string): void {
  hot.source = label
}

// ── 详情抽屉 ──
const detail = reactive<{
  show: boolean
  kind: 'official' | 'community'
  asset: SquareAsset | null
  community: SquareCommunityAsset | null
}>({ show: false, kind: 'official', asset: null, community: null })

const communityDetailTitle = computed(() => detail.community?.asset?.title || '社区模板详情')
const requestDetail = useSquareRequest()

/** 管理端斩断门：任一激活数据面的错误是 suspended 时整页静待 */
const suspendedError = computed(() => {
  const pool = [official.error, community.error, hot.error]
  return pool.find(e => e?.kind === 'suspended') ?? null
})

// 官方列表已包含可公开的模板、变量和样章。社区投稿仍单独读取详情。
function openOfficialDetail(asset: SquareAsset): void {
  detailVersion++
  detail.kind = 'official'
  detail.asset = asset
  detail.community = null
  detail.show = true
}

const comments = ref<CommunityComment[]>([])
const requestComments = useSquareRequest()
const commentText = ref('')
const interactionNotice = ref('')
const posting = ref(false)
let retryComment = { text: '', key: '' }
let detailVersion = 0

async function interact(action: 'save' | 'comment') {
  const id = detail.community?.id
  const revision = session.value?.session_revision
  if (!id || !revision || posting.value || !session.value?.logged_in) return
  const version = detailVersion
  posting.value = true
  try {
    if (action === 'save') {
      await saveCommunityAsset(id, revision)
      if (version === detailVersion) interactionNotice.value = '已收藏到社区素材库'
    } else {
      const text = commentText.value.trim()
      if (!text) return
      if (text !== retryComment.text) retryComment = { text, key: crypto.randomUUID() }
      await submitCommunityComment(id, text, retryComment.key, revision)
      if (version !== detailVersion) return
      if (commentText.value.trim() === text) commentText.value = ''
      retryComment = { text: '', key: '' }
      interactionNotice.value = '评论已提交，审核通过后公开'
    }
  } catch (e) {
    if (e instanceof CloudSquareError && e.kind === 'auth') await loadSession()
    if (version === detailVersion) interactionNotice.value = e instanceof Error ? e.message : '请稍后重试'
  } finally {
    if (version === detailVersion) posting.value = false
  }
}

async function openCommunityDetail(item: SquareCommunityAsset): Promise<void> {
  const version = ++detailVersion
  posting.value = false
  comments.value = []
  commentText.value = ''
  interactionNotice.value = ''
  retryComment = { text: '', key: '' }
  if (session.value?.logged_in) void requestComments(
    signal => fetchCommunityComments(item.id, signal, readRevision.value).catch(error => {
      if (!signal.aborted && version === detailVersion) interactionNotice.value = '评论暂时无法加载'
      throw error
    }),
    result => { if (version === detailVersion) comments.value = result.comments },
  )
  detail.kind = 'community'
  detail.community = item
  detail.asset = null
  detail.show = true
  await requestDetail(
    signal => fetchSquareCommunityDetail(item.id, signal, undefined, readRevision.value),
    data => {
      if (version !== detailVersion) return
      detail.community = data
      if (session.value?.session_revision) void recordCommunityView(item.id, session.value.session_revision).catch(() => undefined)
    },
  )
}

// ── 杂项 ──

const ZONE_ACCENTS: Record<string, string> = {
  genre_hooks: '#10b981',
  creative_components: '#6366f1',
  opening_artifact: '#f59e0b',
  structure_pacing: '#06b6d4',
  packaging_benchmarking: '#ec4899',
}
function zoneAccent(asset: SquareAsset): string {
  return ZONE_ACCENTS[asset.zone ?? ''] ?? 'var(--color-brand, #4f46e5)'
}

function slotLabel(asset: SquareAsset): string {
  const key = asset.slot_key || asset.produces_document
  return key && Object.hasOwn(settingLabels, key) ? settingLabels[key as keyof typeof settingLabels] : ''
}

function resourceAccessLabel(asset: SquareAsset): string {
  if (asset.template_text?.trim()) return '可另存模板'
  return asset.variables?.some(field => field.key) ? '可按变量新建框架' : '仅供阅读'
}

function visibilityLabel(item: SquareCommunityAsset): string {
  if (item.visibility === 'public') return '公开'
  if (item.visibility === 'link') return '链接可见'
  if (item.visibility === 'workspace') return '工作区'
  return ''
}

function publishTimeLabel(item: SquareCommunityAsset): string {
  const ts = item.published_at ?? item.updated_at ?? 0
  if (!ts) return ''
  const diffMs = Date.now() - ts * 1000
  if (!Number.isFinite(diffMs) || diffMs < 0) return ''
  const minutes = Math.floor(diffMs / 60000)
  if (minutes < 60) return `${Math.max(minutes, 1)} 分钟前`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} 小时前`
  const days = Math.floor(hours / 24)
  if (days < 30) return `${days} 天前`
  return new Date(ts * 1000).toLocaleDateString('zh-CN')
}

const AVATAR_PALETTE = ['#6366f1', '#10b981', '#f59e0b', '#ec4899', '#06b6d4', '#8b5cf6']
function avatarColor(item: SquareCommunityAsset): string {
  const seed = item.creator_user_id || item.id || ''
  let h = 0
  for (const ch of seed) h = (h * 31 + ch.codePointAt(0)!) % 997
  return AVATAR_PALETTE[h % AVATAR_PALETTE.length]
}

function authorInitial(item: SquareCommunityAsset): string {
  const name = item.author?.pen_name || item.author?.display_name || '匿'
  return name.slice(0, 1).toUpperCase()
}

function loadTab(tab: TabKey): Promise<void> {
  if (tab === 'trial') return Promise.resolve()
  loadedTabs.add(tab)
  if (tab === 'official') return loadOfficial(true)
  if (tab === 'community') return loadCommunity()
  return loadHot()
}

function resetSessionContent(): void {
  resetRequests.forEach(reset => reset())
  detailVersion++
  posting.value = false
  retryComment = { text: '', key: '' }
  interactionNotice.value = ''
  comments.value = []
  commentText.value = ''
  loadedTabs.clear()
  official.assets = []
  official.nextCursor = ''
  community.assets = []
  community.nextCursor = ''
  hot.items = []
  hot.terms = []
  hot.source = ''
  detail.show = false
  detail.asset = null
  detail.community = null
  void loadTab(activeTab.value)
}

async function refreshAll(): Promise<void> {
  refreshing.value = true
  try {
    const previous = session.value
    await Promise.all([loadSession(), loadGenres(true)])
    // A changed account already triggered resetSessionContent and a new request.
    if (!previous || previous.session_revision === session.value?.session_revision) await loadTab(activeTab.value)
  } finally {
    refreshing.value = false
  }
}

function goHome(): void {
  void router.push('/')
}

// 本地样书无需账号。首次查看在线资源时再读取会话和分类。
async function onTabChange(tab: TabKey): Promise<void> {
  activeTab.value = tab
  if (tab === 'trial') return
  if (!loadedTabs.size) await loadSession()
  if (activeTab.value !== tab) return
  if (tab === 'official' && !loadedTabs.has(tab)) void loadGenres()
  if (!loadedTabs.has(tab) || (tab === 'community' && !community.loading &&
      (!community.assets.length || community.error))) void loadTab(tab)
}
</script>

<style scoped>
.session-notice {
  padding: 10px var(--pp-gutter);
  margin: 0;
  font-size: var(--font-size-label);
  color: var(--app-text-primary);
  background: var(--app-surface);
}

.community-reply {
  box-sizing: border-box;
  display: block;
  margin: 12px 0;
  padding: 10px;
  width: 100%;
  border: 1px solid currentColor;
  border-radius: 8px;
  color: inherit;
  background: transparent;
  resize: vertical;
}

.square-view {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  background: var(--app-surface-subtle);
}

/* ── 顶栏 ── */
.square-topbar {
  display: flex;
  align-items: center;
  gap: 18px;
  padding: 14px var(--pp-gutter);
  background: var(--app-surface);
  border-bottom: 1px solid var(--app-border);
  position: sticky;
  top: 0;
  z-index: 10;
}

.square-back {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1px solid var(--app-border);
  background: var(--app-surface);
  color: var(--app-text-secondary);
  border-radius: 9px;
  padding: 7px 12px 7px 8px;
  font-size: var(--font-size-label);
  cursor: pointer;
  transition: background .16s, border-color .16s, color .16s;
}

.square-back svg {
  width: 15px;
  height: 15px;
}

.square-back:hover {
  color: var(--color-brand, #4f46e5);
  border-color: var(--color-brand, #4f46e5);
}

.square-title-block {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.square-title {
  margin: 0;
  font-size: var(--font-size-heading);
  font-weight: var(--font-weight-strong);
  color: var(--app-text-primary);
  letter-spacing: var(--tracking-title);
}

.square-origin {
  font-size: var(--font-size-caption);
  color: var(--app-text-muted);
}

.square-session {
  display: flex;
  align-items: center;
  gap: 8px;
}

.session-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--font-size-label);
  font-weight: var(--font-weight-strong);
  color: var(--app-text-primary);
  background: var(--app-surface-subtle);
  border: 1px solid var(--app-border);
  border-radius: 999px;
  padding: 5px 12px;
  max-width: 180px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.session-chip.is-on .session-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #10b981;
  flex: none;
}

.session-btn {
  border: 1px solid var(--app-border);
  background: var(--app-surface);
  color: var(--app-text-secondary);
  border-radius: 9px;
  padding: 7px 14px;
  font-size: var(--font-size-label);
  font-weight: var(--font-weight-strong);
  cursor: pointer;
  transition: background .16s, border-color .16s, color .16s;
}

.session-btn:hover:not(:disabled) {
  border-color: var(--color-brand, #4f46e5);
  color: var(--color-brand, #4f46e5);
}

.session-btn.is-login {
  background: var(--color-brand, #4f46e5);
  border-color: var(--color-brand, #4f46e5);
  color: #fff;
}

.session-btn.is-login:hover {
  filter: brightness(1.08);
}

.session-btn:disabled {
  opacity: 0.55;
  cursor: wait;
}

/* ── Tabs ── */
.square-tabs {
  display: flex;
  gap: 4px;
  padding: 8px var(--pp-gutter) 0;
  overflow-x: auto;
  overflow-y: hidden;
  white-space: nowrap;
  background: var(--app-surface);
  border-bottom: 1px solid var(--app-border);
}

.square-tab {
  position: relative;
  border: none;
  background: transparent;
  color: var(--app-text-muted);
  font-size: var(--font-size-body);
  font-weight: var(--font-weight-strong);
  padding: 8px 16px 12px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  transition: color 0.16s ease;
}

.square-tab::after {
  content: '';
  position: absolute;
  left: 12px;
  right: 12px;
  bottom: -1px;
  height: 2.5px;
  border-radius: 2px 2px 0 0;
  background: transparent;
  transition: background 0.16s ease;
}

.square-tab:hover {
  color: var(--app-text-secondary);
}

.square-tab.is-active {
  color: var(--color-brand, #4f46e5);
}

.square-tab.is-active::after {
  background: var(--color-brand, #4f46e5);
}

.tab-count {
  font-size: var(--font-size-caption);
  font-weight: var(--font-weight-strong);
  background: var(--app-surface-subtle);
  color: var(--app-text-muted);
  border-radius: 999px;
  padding: 1px 7px;
}

.square-tab.is-active .tab-count {
  background: color-mix(in srgb, var(--color-brand, #4f46e5) 12%, transparent);
  color: var(--color-brand, #4f46e5);
}

/* ── 主区 ── */
.square-body {
  flex: 1;
  padding: 20px 28px 40px;
  max-width: 1280px;
  width: 100%;
  box-sizing: border-box;
  margin: 0 auto;
}

.filter-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 18px;
  flex-wrap: wrap;
}

.resource-use {
  border: 1px solid var(--app-border);
  border-radius: 8px;
  background: var(--app-surface);
  color: var(--app-text-primary);
  padding: 8px 12px;
  font-size: var(--font-size-label);
}

.genre-chips {
  display: flex;
  align-items: center;
  gap: 7px;
  flex-wrap: wrap;
  flex: 1;
  min-width: 0;
}

.genre-chip {
  --chip-accent: var(--color-brand, #4f46e5);
  border: 1px solid var(--app-border);
  background: var(--app-surface);
  color: var(--app-text-secondary);
  font-size: var(--font-size-label);
  font-weight: var(--font-weight-strong);
  border-radius: 999px;
  padding: 5.5px 13px;
  cursor: pointer;
  transition: all 0.15s ease;
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.genre-chip:hover {
  border-color: var(--chip-accent);
  color: var(--chip-accent);
}

.genre-chip.is-active {
  background: var(--chip-accent);
  border-color: var(--chip-accent);
  color: #fff;
}

.search-box {
  display: flex;
  align-items: center;
  gap: 8px;
  border: 1px solid var(--app-border);
  background: var(--app-surface);
  border-radius: 10px;
  padding: 0 12px;
  width: 240px;
}

.search-icon {
  width: 15px;
  height: 15px;
  color: var(--app-text-muted);
  flex: none;
}

.search-box input {
  border: none;
  outline: none;
  background: transparent;
  color: var(--app-text-primary);
  font-size: var(--font-size-label);
  height: 36px;
  width: 100%;
}

.search-box:focus-within {
  border-color: var(--color-brand, #4f46e5);
}

.sort-switch {
  display: inline-flex;
  border: 1px solid var(--app-border);
  background: var(--app-surface);
  border-radius: 10px;
  padding: 3px;
  gap: 2px;
}

.sort-btn {
  border: none;
  background: transparent;
  color: var(--app-text-muted);
  font-size: var(--font-size-label);
  font-weight: var(--font-weight-strong);
  border-radius: 7px;
  padding: 5px 14px;
  cursor: pointer;
  transition: all 0.15s ease;
}

.sort-btn.is-active {
  background: var(--color-brand, #4f46e5);
  color: #fff;
}

/* ── 卡片网格 ── */
.cards-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));
  gap: 14px;
}

/* 快速切换时保持布局，只有等待较久时才淡化上一组结果。 */
.tab-panel[aria-busy="true"] .cards-grid:has(.asset-card) {
  opacity: .55;
  transition: opacity .12s ease .15s;
}

.asset-card {
  text-align: left;
  border: 1px solid var(--app-border);
  background: var(--app-surface);
  border-radius: 14px;
  padding: 16px;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 9px;
  transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease;
}

.asset-card:hover {
  transform: translateY(-2px);
  border-color: color-mix(in srgb, var(--zone-accent, var(--color-brand, #4f46e5)) 55%, transparent);
  box-shadow: 0 10px 28px rgba(15, 23, 42, 0.1);
}

.card-skeleton {
  height: 170px;
  border-radius: 14px;
  background: linear-gradient(100deg, var(--app-surface-subtle) 40%, var(--app-surface) 50%, var(--app-surface-subtle) 60%);
  background-size: 200% 100%;
  animation: skeleton-slide 1.4s ease infinite;
  border: 1px solid var(--app-border);
}

@keyframes skeleton-slide {
  from { background-position: 120% 0; }
  to { background-position: -80% 0; }
}

.card-zone {
  --zone-accent: var(--color-brand, #4f46e5);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.card-zone > span:first-child {
  font-size: var(--font-size-caption);
  font-weight: var(--font-weight-strong);
  color: var(--zone-accent);
  background: color-mix(in srgb, var(--zone-accent) 11%, transparent);
  padding: 3px 9px;
  border-radius: 6px;
}

.zone-slot {
  font-size: var(--font-size-caption);
  color: var(--app-text-muted);
  border: 1px dashed var(--app-border);
  padding: 2px 7px;
  border-radius: 6px;
}

.card-title {
  margin: 0;
  font-size: var(--font-size-body);
  font-weight: var(--font-weight-strong);
  color: var(--app-text-primary);
  line-height: var(--line-height-title);
}

.card-summary {
  margin: 0;
  font-size: var(--font-size-label);
  line-height: var(--line-height-ui);
  color: var(--app-text-secondary);
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
  overflow: hidden;
}

.card-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
}

.card-tag {
  font-size: var(--font-size-caption);
  color: var(--app-text-muted);
  background: var(--app-surface-subtle);
  padding: 2px 8px;
  border-radius: 5px;
}

.card-metrics {
  margin-top: auto;
  display: flex;
  align-items: center;
  gap: 10px;
  padding-top: 4px;
  border-top: 1px dashed var(--app-border);
}

.metric {
  font-size: var(--font-size-caption);
  font-weight: var(--font-weight-strong);
  color: var(--app-text-muted);
}

.metric.time {
  margin-left: auto;
  font-weight: var(--font-weight-body);
}

.load-more {
  display: block;
  margin: 20px auto 0;
  border: 1px solid var(--app-border);
  background: var(--app-surface);
  color: var(--app-text-secondary);
  font-size: var(--font-size-label);
  font-weight: var(--font-weight-strong);
  border-radius: 10px;
  padding: 9px 26px;
  cursor: pointer;
  transition: background .16s, border-color .16s, color .16s;
}

.load-more:hover:not(:disabled) {
  border-color: var(--color-brand, #4f46e5);
  color: var(--color-brand, #4f46e5);
}

.load-more:disabled {
  opacity: 0.55;
  cursor: wait;
}

/* ── 社区卡 ── */
.community-head {
  display: flex;
  align-items: center;
  gap: 7px;
  min-width: 0;
}

.author-avatar {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  color: #fff;
  font-size: var(--font-size-caption);
  font-weight: var(--font-weight-strong);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: none;
}

.author-name {
  font-size: var(--font-size-label);
  font-weight: var(--font-weight-strong);
  color: var(--app-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.author-grade {
  font-size: var(--font-size-caption);
  font-weight: var(--font-weight-strong);
  color: var(--color-gold, #f59e0b);
  background: color-mix(in srgb, var(--color-gold, #f59e0b) 12%, transparent);
  padding: 1px 7px;
  border-radius: 5px;
  flex: none;
}

.community-visibility {
  margin-left: auto;
  font-size: var(--font-size-caption);
  color: var(--app-text-muted);
  border: 1px solid var(--app-border);
  padding: 1px 7px;
  border-radius: 5px;
  flex: none;
}

.detail-author {
  margin-bottom: 4px;
}

/* ── 空态/错误态 ── */
.empty-block {
  text-align: center;
  padding: 60px 20px;
  color: var(--app-text-muted);
}

.empty-block p {
  margin: 0 0 6px;
  font-size: var(--font-size-body);
}

.empty-sub {
  font-size: var(--font-size-label) !important;
  opacity: 0.75;
}

/* ── 热榜 ── */
.hot-terms {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 7px;
  margin-bottom: 16px;
  padding: 12px 16px;
  background: var(--app-surface);
  border: 1px solid var(--app-border);
  border-radius: 12px;
}

.terms-label {
  font-size: var(--font-size-label);
  font-weight: var(--font-weight-strong);
  color: var(--color-gold, #f59e0b);
  flex: none;
}

.hot-term {
  font-size: var(--font-size-label);
  color: var(--app-text-secondary);
  background: var(--app-surface-subtle);
  padding: 3px 10px;
  border-radius: 999px;
}

.rank-list {
  list-style: none;
  margin: 0;
  padding: 0;
  background: var(--app-surface);
  border: 1px solid var(--app-border);
  border-radius: 14px;
  overflow: hidden;
}

.rank-item {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 14px 18px;
  border-bottom: 1px solid var(--app-border);
}

.rank-item:last-child {
  border-bottom: none;
}

.rank-item.is-top {
  background: color-mix(in srgb, var(--color-brand, #4f46e5) 4%, transparent);
}

.rank-item--skeleton {
  height: 58px;
  background: linear-gradient(100deg, var(--app-surface-subtle) 40%, var(--app-surface) 50%, var(--app-surface-subtle) 60%);
  background-size: 200% 100%;
  animation: skeleton-slide 1.4s ease infinite;
}

.rank-skeleton {
  background: var(--app-surface);
  border: 1px solid var(--app-border);
  border-radius: 14px;
  overflow: hidden;
}

.rank-no {
  width: 26px;
  height: 26px;
  flex: none;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: var(--font-size-label);
  font-weight: var(--font-weight-display);
  border-radius: 8px;
  color: var(--app-text-muted);
  background: var(--app-surface-subtle);
}

.rank-no-1 { background: #f59e0b; color: #fff; }
.rank-no-2 { background: #94a3b8; color: #fff; }
.rank-no-3 { background: #d97706; color: #fff; }

.rank-main {
  flex: 1;
  min-width: 0;
}

.rank-title-row {
  display: flex;
  align-items: baseline;
  gap: 10px;
  min-width: 0;
}

.rank-title {
  font-size: var(--font-size-body);
  font-weight: var(--font-weight-strong);
  color: var(--app-text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.rank-author {
  font-size: var(--font-size-label);
  color: var(--app-text-muted);
  flex: none;
}

.rank-intro {
  margin: 4px 0 0;
  font-size: var(--font-size-label);
  line-height: var(--line-height-ui);
  color: var(--app-text-muted);
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 1;
  overflow: hidden;
}

.rank-side {
  flex: none;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 5px;
}

.rank-source {
  font-size: var(--font-size-caption);
  font-weight: var(--font-weight-strong);
  color: var(--app-text-muted);
}

.rank-tags {
  display: flex;
  gap: 4px;
}

.rank-tag {
  font-size: var(--font-size-caption);
  color: var(--color-brand, #4f46e5);
  background: color-mix(in srgb, var(--color-brand, #4f46e5) 9%, transparent);
  padding: 1px 7px;
  border-radius: 5px;
}

/* ── 详情抽屉内容 ── */
.detail-body {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.detail-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.detail-chip {
  font-size: var(--font-size-caption);
  font-weight: var(--font-weight-strong);
  color: var(--app-text-secondary);
  background: var(--app-surface-subtle);
  padding: 3px 10px;
  border-radius: 6px;
}

.detail-chip.zone {
  color: var(--color-brand, #4f46e5);
  background: color-mix(in srgb, var(--color-brand, #4f46e5) 11%, transparent);
}

.detail-summary {
  margin: 0;
  font-size: var(--font-size-label);
  line-height: var(--line-height-body);
  color: var(--app-text-secondary);
}

.detail-section h4 {
  margin: 0 0 8px;
  font-size: var(--font-size-label);
  font-weight: var(--font-weight-strong);
  color: var(--app-text-muted);
  text-transform: uppercase;
  letter-spacing: var(--tracking-label);
}

.var-row {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 6px 0;
  border-bottom: 1px dashed var(--app-border);
}

.var-row:last-child {
  border-bottom: none;
}

.var-key {
  font-family: var(--font-mono);
  font-size: var(--font-size-caption);
  color: var(--color-brand, #4f46e5);
  background: color-mix(in srgb, var(--color-brand, #4f46e5) 9%, transparent);
  padding: 2px 7px;
  border-radius: 5px;
}

.var-label {
  font-size: var(--font-size-label);
  color: var(--app-text-secondary);
}

.var-required {
  margin-left: auto;
  font-size: var(--font-size-caption);
  color: var(--color-gold, #f59e0b);
}

.detail-pre {
  margin: 0;
  font-size: var(--font-size-label);
  line-height: var(--line-height-body);
  color: var(--app-text-secondary);
  background: var(--app-surface-subtle);
  border: 1px solid var(--app-border);
  border-radius: 10px;
  padding: 12px 14px;
  white-space: pre-wrap;
  word-break: break-word;
  max-height: 320px;
  overflow-y: auto;
}

.detail-metrics {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(88px, 1fr));
  gap: 8px;
}

.dm {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 3px;
  padding: 12px 6px;
  background: var(--app-surface-subtle);
  border-radius: 10px;
}

.dm b {
  font-size: var(--font-size-title);
  color: var(--app-text-primary);
}

.dm span {
  font-size: var(--font-size-caption);
  color: var(--app-text-muted);
}

/* ── 登录弹层 ── */
.login-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 4px 2px;
}

.login-hint {
  margin: 0;
  font-size: var(--font-size-label);
  line-height: var(--line-height-body);
  color: var(--app-text-muted);
  background: var(--app-surface-subtle);
  border-radius: 8px;
  padding: 10px 12px;
}

.login-field {
  display: flex;
  flex-direction: column;
  gap: 5px;
}

.login-field label {
  font-size: var(--font-size-label);
  font-weight: var(--font-weight-strong);
  color: var(--app-text-secondary);
}

.login-field input {
  border: 1px solid var(--app-border);
  border-radius: 8px;
  padding: 9px 12px;
  font-size: var(--font-size-label);
  color: var(--app-text-primary);
  background: var(--app-surface);
  outline: none;
}

.login-field input:focus {
  border-color: var(--color-brand, #4f46e5);
}

.login-error {
  margin: 0;
  font-size: var(--font-size-label);
  color: var(--color-danger, #dc2626);
}

@media (max-height: 800px) {
  .square-topbar { padding-block: 9px }
  .square-body { padding-top: 14px }
  .square-tabs { padding-top: 3px }
}

/* ── 响应式 ── */
@media (max-width: 900px) {
  .square-topbar { flex-wrap: wrap; gap: 10px }
  .square-session { flex-wrap: wrap }
  .square-topbar,
  .square-tabs,
  .square-body {
    padding-left: 16px;
    padding-right: 16px;
  }

  .resource-use,
  .search-box {
    width: 100%;
  }

  .rank-side {
    display: none;
  }
}
</style>

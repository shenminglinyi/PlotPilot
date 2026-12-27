import { ref, toValue, type MaybeRefOrGetter } from 'vue'
import { useRouter } from 'vue-router'
import { useMessage } from 'naive-ui'
import { novelApi, type GenerationPrefsDTO } from '../api/novel'
import { chapterApi } from '../api/chapter'
import { formatApiError, getHttpStatus } from '../utils/apiError'

export interface UseWorkbenchOptions {
  /** 支持 `computed(() => route.params.slug)`，换书时 API 始终用当前 slug */
  slug: MaybeRefOrGetter<string>
}

export function useWorkbench(options: UseWorkbenchOptions) {
  const { slug } = options
  const router = useRouter()
  const message = useMessage()

  // State - Business logic only, no UI state
  const bookTitle = ref('')
  const chapters = ref<{ id: number; number: number; title: string; word_count: number }[]>([])
  /** 本书展示偏好（阶段/章标签等），与 NovelDTO.generation_prefs 对齐 */
  const generationPrefs = ref<GenerationPrefsDTO>({})
  const pageLoading = ref(true)
  const currentChapterId = ref<number | null>(null)
  const chapterContent = ref('')
  const chapterLoading = ref(false)

  /** 右栏子面板 id，与 SettingsPanel 中 foundation / narrative / tactical 的 tab name 一致 */
  const rightPanel = ref<string>('context')

  const loadDesk = async () => {
    const novelId = toValue(slug)
    const [novelData, chaptersData] = await Promise.all([
      novelApi.getNovel(novelId),
      chapterApi.listChapters(novelId)
    ])

    bookTitle.value = novelData.title || novelId

    // Map ChapterDTO[] to the format expected by the UI
    chapters.value = chaptersData.map(ch => ({
      id: ch.number,
      number: ch.number,
      title: ch.title,
      word_count: ch.word_count || 0
    }))

    const gp = novelData.generation_prefs
    generationPrefs.value =
      gp && typeof gp === 'object' ? (gp as GenerationPrefsDTO) : {}
  }

  const goHome = () => {
    router.push('/')
  }

  /**
   * 判断错误是否为 404（后端 EntityNotFoundError / HTTP 404）
   */
  function is404(error: unknown): boolean {
    if (getHttpStatus(error) === 404) return true
    const detail = formatApiError(error)
    return /not\s*found|不存在/i.test(detail)
  }

  const goToChapter = async (id: number, nodeTitle?: string) => {
    if (!Number.isFinite(id) || id < 1) {
      message.error('无效的章节号')
      return
    }

    chapterLoading.value = true
    const novelId = toValue(slug)
    try {
      const chapter = await chapterApi.getChapter(novelId, id).catch(async (err) => {
        if (!is404(err)) throw err
        // 章节正文不存在：静默创建空白记录（对应结构树手动添加的节点）
        await chapterApi.ensureChapter(novelId, id, nodeTitle ?? '')
        return chapterApi.getChapter(novelId, id)
      })
      currentChapterId.value = id
      chapterContent.value = chapter.content || ''
      // 若刚刚是新建的空白章节，刷新侧栏章节列表
      const existed = chapters.value.some((c) => c.number === id)
      if (!existed) {
        await loadDesk()
      }
    } catch (error) {
      const detail = formatApiError(error)
      currentChapterId.value = null
      chapterContent.value = ''
      message.error(
        detail
          ? `加载第 ${id} 章失败：${detail}`
          : `加载第 ${id} 章失败，请确认后端已启动。`
      )
    } finally {
      chapterLoading.value = false
    }
  }

  /** 路由换书：清空当前章视图后重载 desk（由 Workbench watch slug 调用） */
  const reloadDeskForSlugChange = async () => {
    currentChapterId.value = null
    chapterContent.value = ''
    await loadDesk()
  }

  return {
    // State
    bookTitle,
    chapters,
    generationPrefs,
    rightPanel,
    pageLoading,
    currentChapterId,
    chapterContent,
    chapterLoading,

    // Methods
    loadDesk,
    reloadDeskForSlugChange,
    goHome,
    goToChapter,
  }
}

import { computed, reactive, ref, watch, type Ref } from 'vue'
import { useElementSize, useStorage } from '@vueuse/core'

// 两侧分隔条都可以拖动。按编辑区实宽为 360px 任务栏和 680px 手稿留出空间。
const DOCK_MIN_WIDTH = 1040

export function useChapterDeskLayout(container: Ref<HTMLElement | undefined>) {
  const { width } = useElementSize(container)
  const stacked = computed(() => width.value < DOCK_MIN_WIDTH)
  const dockOpen = useStorage('plotpilot.chapterDesk.railExpanded', true)
  const drawerOpen = ref(false)
  const railExpanded = computed({
    get: () => stacked.value ? drawerOpen.value : dockOpen.value,
    set: value => {
      if (stacked.value) drawerOpen.value = value
      else dockOpen.value = value
    },
  })

  // 抽屉是临时视图，调整宽度或回到正文时关闭，不改变用户的宽屏偏好。
  function focusManuscript() {
    drawerOpen.value = false
  }
  watch(stacked, focusManuscript)

  return reactive({
    stacked,
    railExpanded,
    focusManuscript,
    toggleRail() {
      railExpanded.value = !railExpanded.value
    },
    nudgeRailAfterGeneration() {
      railExpanded.value = true
    },
  })
}

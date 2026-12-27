import { onScopeDispose, watch } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { useDialog } from 'naive-ui'

export function useToolGuard(dirty: () => boolean, busy: () => boolean) {
  const dialog = useDialog()
  function confirm(title: string, content: string, positiveText: string) {
    return new Promise<boolean>(resolve => {
      dialog.warning({
        title, content, positiveText, negativeText: '取消',
        onPositiveClick: () => resolve(true),
        onAfterLeave: () => resolve(false),
      })
    })
  }
  function canLeave() {
    if (busy()) return false
    return !dirty() || confirm('放弃未保存的改动？', '离开后，本次编辑的内容会丢失。', '放弃改动')
  }
  function beforeUnload(event: BeforeUnloadEvent) {
    event.preventDefault()
    event.returnValue = true
  }
  watch(() => dirty() || busy(), pending => {
    if (pending) window.addEventListener('beforeunload', beforeUnload)
    else window.removeEventListener('beforeunload', beforeUnload)
  }, { immediate: true })
  onScopeDispose(() => window.removeEventListener('beforeunload', beforeUnload))
  onBeforeRouteLeave(canLeave)
  return { canLeave }
}

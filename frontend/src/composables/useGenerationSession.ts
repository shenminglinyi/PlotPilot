import { computed, onScopeDispose, ref, shallowRef } from 'vue'
import { aiInvocationApi, type InvocationResponseDTO } from '@/api/aiInvocation'
import { formatApiError } from '@/utils/apiError'

/** A request can hand off to a background invocation. Only the latter owns a model task. */
export function useGenerationSession() {
  const controller = shallowRef<AbortController>()
  const sessionId = ref('')
  const attemptId = ref('')
  const status = ref('')
  const received = ref(0)
  const stopping = ref(false)
  const stopError = ref('')
  const canStop = computed(() => Boolean(attemptId.value && sessionId.value))
  let previous = ''

  function reset() {
    controller.value?.abort()
    controller.value = undefined
    previous = ''
    status.value = sessionId.value = attemptId.value = stopError.value = ''
    received.value = 0
    stopping.value = false
  }

  function begin() {
    reset()
    controller.value = new AbortController()
    return controller.value.signal
  }

  function update(payload: InvocationResponseDTO) {
    const state = payload.session.status
    sessionId.value = payload.session.id
    attemptId.value = state === 'generating' ? payload.attempt?.id ?? '' : ''
    const text = payload.attempt?.content ?? ''
    if (text) received.value = text.length
    status.value = state === 'generating'
      ? (received.value ? '正在接收内容' : '任务已启动，等待模型首段响应')
      : state === 'awaiting_pre_call_review' ? '正在确认生成请求'
      : state === 'awaiting_acceptance' ? '正在整理结果'
      : '正在保存结果'
    const changed = text !== previous
    previous = text
    return changed
  }

  async function stop() {
    if (!canStop.value || stopping.value) return
    const id = sessionId.value
    const attempt = attemptId.value
    stopping.value = true
    stopError.value = ''
    try {
      await aiInvocationApi.stop(id, attempt)
      // The next poll confirms cancellation and carries the final partial text.
    } catch (e) {
      if (attemptId.value === attempt) stopError.value = formatApiError(e) || '停止失败，请重试'
    } finally {
      if (sessionId.value === id) stopping.value = false
    }
  }

  onScopeDispose(reset)
  return { begin, update, reset, stop, canStop, stopping, stopError, status, received, sessionId }
}

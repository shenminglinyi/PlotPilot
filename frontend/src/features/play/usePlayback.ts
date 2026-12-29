import { defineAsyncComponent, ref, onBeforeUnmount } from 'vue'
import { useTimeoutFn } from '@vueuse/core'
import { formatApiError, getHttpStatus } from '@/utils/apiError'
import {
  play,
  excerpt,
  type Run,
  type Mutation,
  type Clip,
  type StoryAct,
  type LiveStory,
  type Preview,
} from './api'

export const StoryMap = defineAsyncComponent(() => import('./StoryMap.vue'))
export function useNarration(onFrame?: (frame: Preview) => void) {
  const preview = ref<Preview>({ text: '' })
  const delayed = ref(false)
  const timer = useTimeoutFn(
    () => {
      delayed.value = true
    },
    12000,
    { immediate: false },
  )
  let controller: AbortController | undefined
  function cancel() {
    controller?.abort('player')
  }
  function begin(): LiveStory {
    delayed.value = false
    timer.start()
    controller = new AbortController()
    return {
      controller,
      show(frame) {
        if (frame.text) {
          delayed.value = false
          timer.stop()
        }
        preview.value = frame
        onFrame?.(frame)
      },
    }
  }
  function clear() {
    timer.stop()
    delayed.value = false
    controller = undefined
    preview.value = { text: '' }
  }
  onBeforeUnmount(cancel)
  return { preview, delayed, cancel, begin, clear }
}

export function usePlayback(
  props: { run: Run },
  emit: (event: 'changed' | 'newRun', state: Run) => void,
  closeDesk: () => void,
) {
  const error = ref('')
  const busy = ref('')
  const advancing = ref(false)
  const pendingChoice = ref('')
  const goal = ref('')
  const copied = ref('')
  const limit = ref(0)
  const { preview, delayed, begin, cancel, clear } = useNarration()
  let active = true
  onBeforeUnmount(() => {
    active = false
  })
  async function perform(message: string, task: () => Promise<void>) {
    if (busy.value) return
    error.value = ''
    busy.value = message
    try {
      await task()
    } catch (e) {
      error.value = formatApiError(e, '尚未推进，请重试')
      if (getHttpStatus(e) === 409) {
        try {
          const refreshed = await play.resume(props.run.id)
          if (active) emit('changed', refreshed)
          error.value = '已同步新进度，请重新选择。'
        } catch {
          error.value = '同步进度失败，请刷新页面。'
        }
      }
    } finally {
      clear()
      advancing.value = false
      busy.value = ''
    }
  }
  function update(change: Mutation, cue?: Promise<void>) {
    if (busy.value) return
    advancing.value = change.operation === 'act' || change.operation === 'finish'
    return perform(advancing.value ? '正在演绎下一段…' : '正在保存…', async () => {
      const [state] = await Promise.all([
        play.update(
          props.run,
          change,
          (advancing.value || change.operation === 'message') && props.run.mode === 'open'
            ? begin()
            : undefined,
        ),
        cue,
      ])
      if (active) {
        emit('changed', state)
        if (change.operation === 'resume') closeDesk()
      }
    })
  }
  async function act(choice = '', text = '', cue?: Promise<void>, finish = false) {
    if (busy.value) return
    pendingChoice.value = choice
    await update(
      {
        operation: finish ? 'finish' : 'act',
        choice,
        text,
        request_id: crypto.randomUUID?.() ?? Array.from(crypto.getRandomValues(new Uint32Array(4))).join('-'),
      },
      cue,
    )
    pendingChoice.value = ''
  }
  function finish(text: string) {
    return act('', text, undefined, true)
  }
  function resume(node_id: string) {
    return update({ operation: 'resume', node_id })
  }
  function travel(act: StoryAct, node_id: string) {
    if (act.id === props.run.id) {
      if (props.run.scene.id === node_id) return closeDesk()
      return resume(node_id)
    }
    return perform('正在切换场景…', async () => {
      const next = await play.update(act, { operation: 'resume', node_id })
      if (active) emit('newRun', next)
    })
  }
  function sequel() {
    return perform('正在演绎开场…', async () => {
      const state = await play.sequel(props.run, goal.value, limit.value, begin())
      if (active) emit('newRun', state)
    })
  }
  async function copy(c: Clip) {
    try {
      await navigator.clipboard.writeText(excerpt(c))
      copied.value = c.id
    } catch {
      error.value = '无法访问剪贴板，请选中文本复制。'
    }
  }
  return {
    travel,
    cancel,
    preview,
    delayed,
    advancing,
    finish,
    error,
    busy,
    pendingChoice,
    goal,
    copied,
    limit,
    perform,
    update,
    act,
    resume,
    sequel,
    copy,
  }
}

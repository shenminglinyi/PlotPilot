import { readableErrorMessage } from '@/utils/readableErrorMessage'

import { shallowReactive } from 'vue'

// A reconnect gets a new owner, so closing an old reader cannot clear its successor.
export const thinkingStreams = shallowReactive(new Map<symbol, string>())

type StreamHandlers = {
  signal?: AbortSignal
  onError?: (message: string) => void
}

function decodeFrame(block: string) {
  const lines = block.split(/\r?\n/)
  const data = lines.filter(line => line.startsWith('data:')).map(line => line.slice(5).trimStart())
  if (!data.length) return
  const event = lines.find(line => line.startsWith('event:'))?.slice(6).trim() ?? ''
  let raw: unknown
  try {
    raw = JSON.parse(data.join('\n'))
  } catch {
    throw new Error('未能解析生成服务返回的数据，请检查网关配置')
  }
  if (!raw || typeof raw !== 'object') throw new Error('生成服务返回了无法识别的数据')
  return { event, data: raw as Record<string, unknown> }
}

export async function* readSse(body: ReadableStream<Uint8Array>, signal?: AbortSignal, onActivity?: () => void, sessionId = '') {
  const owner = Symbol()
  const reader = body.getReader()
  try {
    const decoder = new TextDecoder()
    let pending = ''
    while (!signal?.aborted) {
      const { done, value } = await reader.read()
      if (value?.length) onActivity?.()
      pending += decoder.decode(value, { stream: !done })
      const blocks = pending.split(/\r?\n\r?\n/)
      pending = done ? '' : blocks.pop() ?? ''
      for (const block of blocks) {
        if (signal?.aborted) return
        const frame = decodeFrame(block)
        if (frame?.event === 'thinking') {
          if (frame.data.active === true) thinkingStreams.set(owner, sessionId)
          else thinkingStreams.delete(owner)
        } else if (frame) yield frame
      }
      if (done) return
    }
  } finally {
    thinkingStreams.delete(owner)
    void reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}

/** POST SSE streams share framing, UTF-8 decoding and cancellation, but not domain events. */
export async function postGenerationStream(
  url: string,
  body: string,
  handlers: StreamHandlers,
  dispatch: (data: Record<string, unknown>, event: string) => boolean,
  allowEof = false,
) {
  const { signal } = handlers
  try {
    const res = await fetch(url, { method: 'POST', body, signal, headers: { 'Content-Type': 'application/json' } })
    if (!res.ok || !res.body) {
      const detail = await res.text().catch(() => '')
      throw new Error(readableErrorMessage(detail) || 'HTTP ' + res.status)
    }
    for await (const frame of readSse(res.body, signal)) {
      if (signal?.aborted || dispatch(frame.data, frame.event)) return
    }
    if (!allowEof && !signal?.aborted) throw new Error('连接提前中断，未收到完成确认。请检查已生成内容后重试。')
  } catch (error) {
    if (!signal?.aborted) handlers.onError?.(error instanceof Error ? error.message : '连接生成服务失败')
  }
}

type BackendStatus = { running: boolean; port: number }
type Invoke = <T>(command: string) => Promise<T>
type ConnectionOptions = {
  tauriBackendWaitMs: number
  tauriBackendPollMs: number
  tauriHealthCheckTimeoutMs: number
}

export class ServiceUnavailable extends Error {}

/** 仅连接当前桌面进程分配的端口。端口已分配不代表 API 已就绪。 */
export async function connectLocalService(invoke: Invoke, options: ConnectionOptions): Promise<string> {
  const deadline = Date.now() + options.tauriBackendWaitMs
  const timeout = new ServiceUnavailable('本地服务响应超时，请稍后重试。')
  // IPC 也计入同一时间预算，超时后迟到的应答不能覆盖下一次连接。
  async function command<T>(name: string) {
    let timer: ReturnType<typeof setTimeout> | undefined
    try {
      return await Promise.race([
        invoke<T>(name),
        new Promise<never>((_, reject) => {
          timer = setTimeout(() => reject(timeout), Math.max(0, deadline - Date.now()))
        }),
      ])
    } finally {
      clearTimeout(timer)
    }
  }

  const port = await command<number>('ensure_backend_started')
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    throw new ServiceUnavailable('未能分配本地服务端口，请重试。')
  }

  const origin = 'http://127.0.0.1:' + port
  let checkProcessAt = Date.now() + 1000
  while (Date.now() < deadline) {
    const controller = new AbortController()
    const budget = Math.min(options.tauriHealthCheckTimeoutMs, deadline - Date.now())
    const timer = setTimeout(() => controller.abort(), budget)
    try {
      const response = await fetch(origin + '/health', { signal: controller.signal, cache: 'no-store' })
      if (response.ok) return origin + '/api/v1'
    } catch {
      // 冷启动时服务尚未监听，继续等待。
    } finally {
      clearTimeout(timer)
    }

    if (Date.now() >= checkProcessAt) {
      const status = await command<BackendStatus>('get_backend_status')
      if (!status.running || status.port !== port) {
        throw new ServiceUnavailable('本地服务已停止，请重新连接。')
      }
      checkProcessAt = Date.now() + 1000
    }
    const delay = Math.min(options.tauriBackendPollMs, deadline - Date.now())
    if (delay > 0) await new Promise(resolve => setTimeout(resolve, delay))
  }
  throw timeout
}

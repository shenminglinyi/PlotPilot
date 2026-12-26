// node --experimental-strip-types scripts/test-startup.mjs
import assert from 'node:assert/strict'
import { connectLocalService, ServiceUnavailable } from '../src/api/localService.ts'
import { depart, glide } from '../src/startup/paperFlight.ts'

const options = { tauriBackendWaitMs: 200, tauriBackendPollMs: 1, tauriHealthCheckTimeoutMs: 20 }
const invoke = async name => {
  assert.equal(name, 'ensure_backend_started')
  return 19000
}
const originalFetch = globalThis.fetch
const realNow = Date.now
try {
  let probes = 0
  globalThis.fetch = async (url, { signal }) => {
    assert.equal(url, 'http://127.0.0.1:19000/health')
    assert.ok(!signal.aborted)
    if (++probes === 1) throw new Error('starting')
    return { ok: probes > 2 }
  }
  assert.equal(await connectLocalService(invoke, options), 'http://127.0.0.1:19000/api/v1')
  assert.equal(probes, 3)
  for (const port of [0, -1, 65536, '123', 1.5]) {
    await assert.rejects(connectLocalService(async () => port, options), ServiceUnavailable)
  }
  assert.equal(probes, 3)

  const short = { ...options, tauriBackendWaitMs: 20 }
  await assert.rejects(connectLocalService(() => new Promise(() => {}), short), /超时/)
  globalThis.fetch = (_, { signal }) => new Promise((_, reject) => {
    signal.addEventListener('abort', () => reject(signal.reason), { once: true })
  })
  await assert.rejects(connectLocalService(invoke, short), /超时/)

  let now = realNow()
  Date.now = () => now
  globalThis.fetch = async () => {
    now += 1100
    return { ok: false }
  }
  const long = { ...options, tauriBackendWaitMs: 30000 }
  for (const status of [{ running: false, port: 19000 }, { running: true, port: 19001 }]) {
    const exited = async name => name === 'get_backend_status' ? status : 19000
    await assert.rejects(connectLocalService(exited, long), /停止/)
  }
} finally {
  globalThis.fetch = originalFetch
  Date.now = realNow
}

// 任意时刻服务就绪，飞机从当前姿态连续飞出，不能倒退或遮住品牌字标。
for (let i = 0; i <= 600; i++) {
  const pose = glide(i / 10)
  assert.deepEqual(depart(pose, 0), pose)
  let previous = pose
  for (let frame = 1; frame <= 60; frame++) {
    const next = depart(pose, frame / 60)
    assert.ok(next.x > previous.x && next.y < previous.y)
    assert.ok(next.x > .67 || next.y > .40)
    previous = next
  }
  assert.ok(previous.x > 1.08 && previous.y < .2)
}
console.log('Startup service and flight motion checks passed.')

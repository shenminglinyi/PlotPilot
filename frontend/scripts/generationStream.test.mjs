import { after, test } from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'vite'

const server = await createServer({
  server: { middlewareMode: true, watch: null, hmr: false },
  optimizeDeps: { noDiscovery: true },
})
after(() => server.close())
const { postGenerationStream } = await server.ssrLoadModule('/src/api/generationStream.ts')
const { extractWorldbuildingPartial, extractArrayObjectsPartial, outlinePreview } = await server.ssrLoadModule('/src/utils/partialJsonStream.ts')

function response(text) {
  return new Response(new ReadableStream({
    start(controller) {
      for (const byte of new TextEncoder().encode(text)) controller.enqueue(Uint8Array.of(byte))
      controller.close()
    },
  }))
}

test('split UTF-8, CRLF, heartbeat, and final frame without a newline', async t => {
  const data = ': ping\r\n\r\nevent: data\r\ndata: {"text":"起风了"}\r\n\r\nevent: done\ndata: {}'
  t.mock.method(globalThis, 'fetch', async () => response(data))
  const frames = []
  await postGenerationStream('/', '{}', { onError: assert.fail }, (payload, event) => {
    frames.push([event, payload])
    return event === 'done'
  })
  assert.deepEqual(frames, [['data', { text: '起风了' }], ['done', {}]])
})

test('initial failure, malformed frame and premature EOF terminate exactly once without retry', async t => {
  const errors = []
  const mock = t.mock.method(globalThis, 'fetch', async () => { throw new Error('offline') })
  const run = () => postGenerationStream('/', '{}', { onError: message => errors.push(message) }, () => false)
  await run()
  mock.mock.mockImplementation(async () => response('data: not-json\n\n'))
  await run()
  mock.mock.mockImplementation(async () => response('data: {"type":"phase"}\n\n'))
  await run()
  assert.equal(errors.length, 3)
  assert.equal(errors[0], 'offline')
  assert.match(errors[2], /提前中断/)
  assert.equal(mock.mock.callCount(), 3)
})

test('abort suppresses delayed events and errors from a replaced stream', async t => {
  const controller = new AbortController()
  t.mock.method(globalThis, 'fetch', async () => response('data: {}\n\ndata: {}\n\n'))
  let count = 0
  await postGenerationStream('/', '{}', { signal: controller.signal, onError: assert.fail }, () => {
    count++
    controller.abort()
    return false
  })
  assert.equal(count, 1)
})

test('partial style and open dimension strings are visible before the closing quote', () => {
  assert.equal(extractWorldbuildingPartial('{"style":"山中有雾').style, '山中有雾')
  const data = '{"style":"山中有雾","worldbuilding":{"core_rules":{"power_system":"以风为刃'
  const live = extractWorldbuildingPartial(data)
  assert.equal(live.styleComplete, true)
  assert.equal(live.writingDimension, 'core_rules')
  assert.equal(live.dims.core_rules.power_system, '以风为刃')
  assert.equal(extractWorldbuildingPartial(data + '"}}}').writingDimension, undefined)
})

test('names and descriptions render before a whole object arrives and outlines hide JSON', () => {
  for (const key of ['characters', 'locations']) {
    const partial = '{"' + key + '":[{"name":"白鹭","description":"来自远方'
    assert.deepEqual(extractArrayObjectsPartial(partial, key), [{ name: '白鹭', description: '来自远方' }])
    assert.equal(extractArrayObjectsPartial(partial + '"}]}', key).length, 1)
  }
  const outline = '{"stage_plan":[{"label":"开端","summary":"渡过北海'
  assert.equal(outlinePreview(outline, { summary: '阶段任务' }), '开端\n阶段任务 · 渡过北海')
})

import { after, test } from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'vite'

const server = await createServer({
  server: { middlewareMode: true, watch: null, hmr: false },
  // The fetch contract runs without a DOM. Keep Axios toast rendering out of Node SSR.
  plugins: [{
    name: 'community-test-notifier',
    enforce: 'pre',
    resolveId(id) {
      if (id === '../support/feedbackNotifier') return '\0virtual:community-test-notifier'
    },
    load(id) {
      if (id === '\0virtual:community-test-notifier') return 'export function emitAxiosFeedbackIncident() {}'
    },
  }],
  optimizeDeps: { noDiscovery: true },
})
after(() => server.close())
const api = await server.ssrLoadModule('/src/api/cloudSquare.ts')

function proxy(t, respond) {
  globalThis.window = { setTimeout, clearTimeout }
  t.after(() => { delete globalThis.window })
  t.mock.method(globalThis, 'fetch', async (url, init) => {
    assert.ok(url.endsWith('/api/v1/cloud/proxy'))
    return Response.json(respond(JSON.parse(init.body)))
  })
}

test('skip a filtered empty page and use the publication id for the detail and save', async t => {
  const row = { id: 'pub-1', asset: { id: 'original', title: '潮声' } }
  const requests = []
  proxy(t, request => {
    requests.push(request)
    const data = [
      { assets: [], next_cursor: 'cursor-2' },
      { assets: [row], next_cursor: '' },
      { asset: row, viewer_tier: 'member' },
      { item: row },
    ][requests.length - 1]
    return { status_code: 200, body: { data } }
  })
  const page = await api.fetchSquareCommunity({ q: '潮' })
  assert.equal(requests[1].params.cursor, 'cursor-2')
  assert.equal(requests[1].params.q, '潮')
  const detail = await api.fetchSquareCommunityDetail(page.assets[0].id)
  assert.deepEqual(detail, row)
  await api.saveCommunityAsset(detail.id, 'current')
  assert.deepEqual(requests[3].body, { asset_id: 'pub-1' })
})

test('do not show an upstream failure as an empty list or a successful comment', async t => {
  proxy(t, request => request.method === 'GET'
    ? { status_code: 200, body: { data: {} } }
    : { status_code: 429, body: { detail: '请稍后重试' } })
  await assert.rejects(api.fetchSquareCommunity(), /列表格式异常/)
  await assert.rejects(api.submitCommunityComment('pub', '评论', 'key', 'current'), /请稍后重试/)
})

test('cloud interactions send only the explicit UI fields and the local login revision', async t => {
  const requests = []
  proxy(t, request => {
    requests.push(request)
    return { status_code: 200, body: { data: {} } }
  })
  await api.recordCommunityView('work', 'current')
  await api.submitCommunityComment('work', '发出的评论', 'retry-key', 'current')
  await api.saveCommunityAsset('work', 'current')
  assert.equal(requests.length, 3)
  assert.ok(requests.every(r => r.session_revision === 'current' && r.method === 'POST'))
  assert.equal(requests[0].path, '/api/v1/prompt-square/community/assets/work/events')
  assert.equal(requests[0].body.event_type, 'view')
  assert.deepEqual(Object.keys(requests[0].body).sort(), ['event_type', 'idempotency_key'])
  assert.deepEqual(requests[1].body, { body: '发出的评论', idempotency_key: 'retry-key' })
  assert.deepEqual(requests[2].body, { asset_id: 'work' })
  await assert.rejects(api.submitCommunityComment('work', '未发出的草稿', 'pending', ''), /登录状态/)
  assert.equal(requests.length, 3)
})

test('do not expose another resource when the detail id disagrees', async t => {
  proxy(t, () => ({ status_code: 200, body: { data: { asset: { id: 'other' } } } }))
  await assert.rejects(api.fetchSquareCommunityDetail('selected'), /不符/)
})

test('expired session, access denial and suspension have distinct UI states', async t => {
  const statuses = [
    { status_code: 401, body: {} },
    { status_code: 403, body: {} },
    { status_code: 403, body: { detail: api.KERNEL_SQUARE_SUSPENDED_DETAIL } },
  ]
  proxy(t, () => statuses.shift())
  for (const kind of ['auth', 'upstream', 'suspended']) {
    await assert.rejects(api.fetchHotNovels(), error => error.kind === kind)
  }
})

test('login failures do not echo credentials or upstream error text', async t => {
  globalThis.window = { setTimeout, clearTimeout }
  t.after(() => { delete globalThis.window })
  t.mock.method(globalThis, 'fetch', async (url, init) => {
    assert.ok(url.endsWith('/api/v1/cloud/session'))
    assert.deepEqual(JSON.parse(init.body), { username: 'reader', password: 'test-only-value' })
    return Response.json({ detail: 'test-only-value' }, { status: 401 })
  })
  await assert.rejects(api.loginCloudSession('reader', 'test-only-value'),
    error => !error.message.includes('test-only-value') && error.message.includes('登录未成功'))
})

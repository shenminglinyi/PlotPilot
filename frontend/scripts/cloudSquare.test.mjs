import { after, test } from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'vite'

const server = await createServer({
  server: { middlewareMode: true, watch: null, hmr: false },
  optimizeDeps: { noDiscovery: true },
})
after(() => server.close())
const api = await server.ssrLoadModule('/src/api/cloudSquare.ts')

const opening = await server.ssrLoadModule('/src/domain/opening.ts')

function proxy(t, respond) {
  globalThis.window = { setTimeout, clearTimeout }
  t.after(() => { delete globalThis.window })
  t.mock.method(globalThis, 'fetch', async (url, init) => {
    assert.ok(url.endsWith('/api/v1/cloud/proxy'))
    return Response.json(respond(JSON.parse(init.body)))
  })
}

test('official settings use slot, style uses zone, and resetting clears both', async t => {
  const params = []
  proxy(t, request => {
    assert.equal(request.path, '/api/v1/prompt-square/assets')
    params.push(request.params)
    return { status_code: 200, body: { data: { assets: [], next_cursor: '' } } }
  })
  for (const use of ['work', 'resource', 'stage']) {
    await api.fetchSquareAssets({ use, genre: 'mystery', cursor: 'next' })
    assert.deepEqual(params.at(-1), { slot: use, genre: 'mystery', cursor: 'next', limit: 24 })
  }
  await api.fetchSquareAssets({ use: 'writing_style' })
  assert.deepEqual(params.at(-1), { zone: 'writing_style', limit: 24 })
  await api.fetchSquareAssets({ use: '' })
  assert.deepEqual(params.at(-1), { limit: 24 })
})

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

test('opening imports only full documents and does not fall back to a summary', async t => {
  const asset = { documents: [
    { key: 'work', markdown: '雨夜' }, { key: 'resource', markdown: '旅人' }, { key: 'stage', content: '天亮' },
  ] }
  proxy(t, request => {
    assert.equal(request.params.purpose, 'open_book')
    return { status_code: 200, body: { data: { asset: { id: 'publication', asset } } } }
  })
  const row = await api.fetchSquareCommunityDetail('publication', undefined, 'open_book')
  assert.deepEqual(opening.readMaterial(row.asset, 'all'), { work: '雨夜', resource: '旅人', stage: '天亮' })
  assert.deepEqual(opening.readMaterial(asset, 'resource'), { resource: '旅人' })
  asset.documents[2] = { key: 'stage', locked: true, summary: '摘要', markdown: '禁止读取' }
  assert.throws(() => opening.readMaterial(asset, 'all'))
  assert.deepEqual(opening.readMaterial({ structured_payload: { pace: { target: '缓慢' } } }, 'style'), { style: '节奏：缓慢' })
})

test('sharing sends only the chosen scope with the current login revision', async t => {
  const draft = { work:'故事创意', resource:'人物', stage:'终局', style:'短句' }
  const requests = []
  proxy(t, request => {
    requests.push(request)
    return { status_code: 201, body: { data: {} } }
  })
  for (const kind of ['book_seed', 'writing_style']) {
    const body = opening.buildSubmission(kind, draft, '标题', '简介', 'nonce')
    await api.submitSquareMaterial(body, 'session')
  }
  assert.equal(requests[0].path, '/api/v1/prompt-square/community/submissions')
  assert.equal(requests[0].session_revision, 'session')
  assert.equal(requests[0].body.style, undefined)
  assert.equal(requests[0].body.stage, '终局')
  assert.deepEqual(requests[1].body, { kind:'writing_style', title:'标题', summary:'简介', idempotency_key:'nonce', style:'短句' })
})


test('bind list, detail and comments to the selected login including guests', async t => {
  const requests = []
  proxy(t, request => {
    requests.push(request)
    return { status_code: 200, body: { data: { assets: [], asset: { id: 'public' }, comments: [] } } }
  })
  for (const revision of ['', 'active-login']) {
    await api.fetchSquareCommunity({}, undefined, revision)
    await api.fetchSquareCommunityDetail('public', undefined, 'open_book', revision)
    await api.fetchCommunityComments('public', undefined, revision)
    assert.ok(requests.splice(0).every(r => r.session_revision === revision && r.method === 'GET'))
  }
})

test('upstream outages reach reads and writes without misdiagnosing a local outage', async t => {
  globalThis.window = { setTimeout, clearTimeout }
  t.after(() => { delete globalThis.window })
  t.mock.method(globalThis, 'fetch', async () => Response.json({ detail: 'private' }, { status: 502 }))
  for (const run of [() => api.fetchHotNovels(), () => api.saveCommunityAsset('public', 'active-login')]) {
    await assert.rejects(run(), e => e.kind === 'upstream' && e.upstreamStatus === 502 && !e.message.includes('private'))
  }
})

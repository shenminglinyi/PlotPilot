import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'vite'

const server = await createServer({
  server: { middlewareMode: true, watch: null, hmr: false },
  optimizeDeps: { noDiscovery: true },
})
after(() => server.close())
const {
  createProfile,
  hasCustomEndpoint,
  prepareProfiles,
  canConnectProfile,
  toDraft,
  catalogIdentity,
  gatewayCacheKey,
  readCachedModels,
  writeCachedModels,
  buildModelSelectOptions,
} = await server.ssrLoadModule('/src/components/workbench/llmProfiles.ts')

test('explicit endpoint, API mode and local preset survive a round trip', () => {
  const main = { ...createProfile('main'), base_url: 'http://localhost:3425/v1' }
  for (const override of [
    { api_id: 'openai_responses' }, { api_id: 'openai_chat' },
    { base_url: main.base_url }, { preset_key: 'magpie' }, { api_key: 'test' },
  ]) {
    const task = { ...createProfile('task'), ...override }
    const endpoints = { [task.id]: hasCustomEndpoint(task, main) }
    assert.equal(endpoints[task.id], true)
    const [, saved] = prepareProfiles({ profiles: [main, task] }, main.id, endpoints)
    for (const [key, value] of Object.entries(override)) assert.equal(saved[key], value)
    assert.equal(hasCustomEndpoint(toDraft(saved), main), true)
  }
})

test('switching the active profile only migrates shared tasks and preserves drafts', () => {
  const local = { ...createProfile('local'), base_url: 'http://localhost:3425/v1' }
  const next = createProfile('next', 'anthropic')
  const task = { ...createProfile('task'), model: 'task-model', api_key: 'old', api_id: 'openai_chat' }
  const draft = { profiles: [local, next, task] }
  const [previous, , shared] = prepareProfiles(draft, next.id, { [task.id]: false })
  assert.equal(previous.base_url, local.base_url)
  assert.equal(shared.protocol, next.protocol)
  assert.equal(shared.model, task.model)
  assert.equal(shared.api_key, '')
  assert.equal(shared.clear_api_key, true)
  assert.equal(shared.api_id, '')
  assert.equal(shared.use_legacy_chat_completions, false)
  const restored = prepareProfiles(draft, next.id, { [task.id]: true })[2]
  assert.equal(restored.api_key, 'old')
  assert.equal(restored.api_id, 'openai_chat')
})

test('keyless local access cannot be inherited by a different remote endpoint', () => {
  const local = { ...createProfile('local'), base_url: 'http://127.0.0.1:3425/v1' }
  const task = createProfile('task')
  assert.equal(canConnectProfile(task, local, true), true)
  assert.equal(canConnectProfile({ ...task, base_url: 'https://example.invalid' }, local, true), false)
  assert.equal(canConnectProfile({ ...task, protocol: 'anthropic' }, local, true), false)
})

test('model catalog cache persists per gateway and updates on refresh', async () => {
  const store = new Map()
  const storage = {
    getItem: key => store.get(key) ?? null,
    setItem: (key, value) => { store.set(key, value) },
  }
  const presets = [
    { key: 'magpie', label: 'Magpie', protocol: 'openai', default_base_url: 'http://127.0.0.1:3425/v1', default_model: '', description: '', tags: ['local'] },
  ]
  const magpie = { ...createProfile('magpie'), preset_key: 'magpie', base_url: 'http://127.0.0.1:3425/v1/' }
  const key = await gatewayCacheKey(catalogIdentity(magpie, presets))
  assert.match(key, /^[a-f0-9]{64}$/)
  assert.deepEqual(readCachedModels(key, storage), [])

  writeCachedModels(key, [
    { id: 'model-a', name: 'model-a', owned_by: 'test' },
    { id: 'model-b', name: 'model-b', owned_by: 'test' },
    { id: 'model-a', name: 'model-a', owned_by: 'test' },
  ], storage)
  assert.deepEqual(readCachedModels(key, storage).map(m => m.id), ['model-a', 'model-b'])

  // Refreshing overwrites with latest upstream models without affecting other gateways.
  const otherKey = await gatewayCacheKey(catalogIdentity({ ...createProfile('other'), base_url: 'https://openrouter.ai/api/v1' }, presets))
  writeCachedModels(otherKey, [{ id: 'or/model-x', name: 'or/model-x', owned_by: '' }], storage)
  writeCachedModels(key, [{ id: 'model-c', name: 'model-c', owned_by: '' }], storage)
  assert.deepEqual(readCachedModels(key, storage).map(m => m.id), ['model-c'])
  writeCachedModels(key, [], storage)
  assert.deepEqual(readCachedModels(key, storage), [])
  assert.deepEqual(readCachedModels(otherKey, storage).map(m => m.id), ['or/model-x'])
})

test('model select options keep all fetched models visible when a model is already selected', () => {
  const models = [
    { id: 'model-a', name: 'model-a', owned_by: '' },
    { id: 'model-b', name: 'model-b', owned_by: '' },
    { id: 'model-c', name: 'model-c', owned_by: '' },
  ]
  assert.deepEqual(
    buildModelSelectOptions(models, 'model-a').map(o => o.value),
    ['model-a', 'model-b', 'model-c'],
  )
  assert.deepEqual(
    buildModelSelectOptions(models, 'custom-retired-model').map(o => o.value),
    ['custom-retired-model', 'model-a', 'model-b', 'model-c'],
  )
})

test('catalog resolves protocol defaults and normalizes the same suffixes as the backend', () => {
  for (const [protocol, root, suffix] of [
    ['openai', 'https://api.openai.com/v1', '/responses'],
    ['anthropic', 'https://api.anthropic.com', '/v1'],
    ['anthropic', 'https://api.anthropic.com', '/v1/messages'],
    ['gemini', 'https://generativelanguage.googleapis.com/v1beta', '/models'],
  ]) {
    const identity = base_url => catalogIdentity({ ...createProfile('test'), protocol, base_url }, [])
    assert.equal(identity(''), identity(root))
    assert.equal(identity(root + suffix + '/'), identity(root))
  }
})

test('catalog follows inherited gateway and isolates accounts without storing raw keys', async () => {
  const main = { ...createProfile('a'), base_url: 'https://one.test/v1', api_key: 'example-a' }
  const role = { ...createProfile('b'), api_key: 'example-b' }
  const key = async (profile, parent) => gatewayCacheKey(catalogIdentity(profile, [], parent))
  const first = await key(role, main)
  assert.ok(first && !first.includes(role.api_key))
  assert.equal(first, await key({ ...role, base_url: main.base_url }))
  assert.notEqual(first, await key(role, { ...main, base_url: 'https://two.test/v1' }))
  assert.notEqual(first, await key(main))
  assert.equal(await key({ ...role, api_key: '' }, main), await key(main))
})

import { test, after } from 'node:test'
import assert from 'node:assert/strict'
import { createServer } from 'vite'

const server = await createServer({
  server: { middlewareMode: true, watch: null, hmr: false },
  optimizeDeps: { noDiscovery: true },
})
after(() => server.close())
const { createProfile, hasCustomEndpoint, prepareProfiles, canConnectProfile, toDraft } =
  await server.ssrLoadModule('/src/components/workbench/llmProfiles.ts')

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

import assert from 'node:assert/strict'
import { access, readdir } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { createServer } from 'vite'

const root = fileURLToPath(new URL('../', import.meta.url))
const server = await createServer({
  root, configFile: false, logLevel: 'error',
  server: { middlewareMode: true, hmr: false, watch: null },
  optimizeDeps: { noDiscovery: true },
})
try {
  const { portraits, byId, modelPortrait } = await server.ssrLoadModule('/src/features/play/portraitCatalog.ts')
  const folder = root + 'src/features/play/portraits/'
  assert.equal(portraits.length, byId.size)
  assert.equal(portraits.length, (await readdir(folder)).filter(f => f.endsWith('.webp')).length)
  for (const p of portraits) {
    assert.ok(p.url, p.id)
    await access(folder + p.id + '.webp')
  }
  const journey = { portraits: { 我: 'space-6', 安: 'space-1', 钴: 'space-7' } }
  assert.equal(modelPortrait(journey, '').id, 'space-6')
  assert.equal(modelPortrait(journey, '安').gender, '女')
  assert.equal(modelPortrait(journey, '钴').gender, '机械')
  assert.equal(modelPortrait(journey, '新角色'), undefined)
  assert.equal(modelPortrait({ portraits: { 我: '都市 青年' } }, ''), undefined)
  assert.equal(modelPortrait({ portraits: { 我: 'https://example.invalid' } }, ''), undefined)
  assert.ok(portraits.every(p => p.gender && p.age && p.theme && p.tags.length))
  console.log('Verified', portraits.length, 'assets, model selections, tags and legacy saves.')
} finally {
  await server.close()
}

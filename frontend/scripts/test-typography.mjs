// node --experimental-strip-types scripts/test-typography.mjs
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { FONT_SIZE_PRESETS, normalizeManuscript, readTypography, readingSizes } from '../src/design/typography.ts'

const css = readFileSync(new URL('../public/fonts/typography.css', import.meta.url), 'utf8')
const common = css.match(/:root\s*\{([^}]+)\}/)[1]
for (const { value } of FONT_SIZE_PRESETS) {
  const scope = css.split('[data-font-size="' + value + '"]')[1].split('}')[0]
  const props = new Map([...(common + scope).matchAll(/(--[\w-]+):\s*([^;]+)/g)].map(m => [m[1], m[2]]))
  const metrics = readTypography({ getPropertyValue: key => props.get(key) ?? '' })
  assert.ok(metrics.sans && metrics.mono && metrics.strong && metrics.regular && metrics.leading)
  assert.ok(metrics.scale > 0)
  for (const role of ['caption', 'label', 'body', 'section', 'title', 'heading', 'page', 'display']) {
    assert.match(metrics[role], /^\d+px$/)
  }
}

for (const value of ['', ' ', '0', '-1', 'invalid', 'Infinity']) {
  assert.equal(readTypography({ getPropertyValue: () => value }).scale, 1)
}

for (const spacing of ['compact', 'normal', 'relaxed']) {
  for (const size of [null, ...readingSizes]) {
    const style = { spacing, size }
    assert.deepEqual(normalizeManuscript(JSON.parse(JSON.stringify(style))), style)
    // 旧版用户切换过字体时也沿用全局字体，不丢字号和行距。
    for (const face of ['serif', 'sans']) {
      assert.deepEqual(normalizeManuscript({ ...style, face }), style)
    }
  }
}

for (const value of [null, {}, false, { size: 0, spacing: 'large' },
  { size: '16px', spacing: null }, { size: -1 }, { size: 1000 }]) {
  assert.deepEqual(normalizeManuscript(value), { size: null, spacing: 'normal' })
}
assert.deepEqual(normalizeManuscript({ size: 21, spacing: 'compact' }), { size: null, spacing: 'compact' })
console.log('Typography metrics, manuscript settings and storage fallback tests passed.')

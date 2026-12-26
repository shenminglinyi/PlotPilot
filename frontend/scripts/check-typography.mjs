// Keep this check dependency-free so the Node 20 and desktop builds run the same checks.
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { join } from 'node:path'

const root = fileURLToPath(new URL('../', import.meta.url))
const read = name => readFileSync(join(root, name), 'utf8')
const sheet = read('public/fonts/typography.css')
const definitions = new Set([...sheet.matchAll(/(--[\w-]+)\s*:/g)].map(m => m[1]))
// Theme controls, headings and labels must all use the same sans-serif stack.
for (const [, role, value] of sheet.matchAll(/--type-([\w-]+):\s*([^;]+);/g)) {
  const family = role === 'code' ? 'mono' : 'sans'
  assert.ok(value.endsWith('var(--font-' + family + ')'), 'Unexpected font for ' + role)
}
const roles = [...definitions].filter(key => key.startsWith('--font-size-'))
const presets = [...sheet.matchAll(/\[data-font-size="(\w+)"\]\s*\{([^}]+)}/g)]
const sizes = new Map()
for (const [, name, rules] of presets) {
  const values = new Map([...rules.matchAll(/(--font-size-[\w-]+):\s*(\d+)px;/g)].map(m => [m[1], Number(m[2])]))
  let last = 12
  for (const role of roles) {
    const size = values.get(role)
    assert.ok(size >= last, name + ' missing or out of order: ' + role)
    last = size
  }
  sizes.set(name, values)
}
const ordered = ['small', 'medium', 'large', 'xlarge']
assert.equal(sizes.size, ordered.length)
for (const role of roles) {
  const steps = ordered.map(name => sizes.get(name).get(role))
  assert.ok(steps.every((n, i) => !i || n >= steps[i - 1]), 'Non-monotonic sizes: ' + role)
}

for (const entry of ['index.html', 'public/architecture.html']) {
  assert.ok(read(entry).includes('/fonts/typography.css'), entry + ' must load the shared scale')
}
const files = readdirSync(join(root, 'src'), { recursive: true })
  .filter(file => /\.(vue|css|ts|js)$/.test(file)).map(file => join('src', file))
files.push('public/architecture.html', 'index.html')
const raw = [
  /data-reading-face|--font-reading|--font-serif|--font-brand|\/fonts\/brand\.css/g,
  /(?<![\w-])(?:font-style|fontStyle)\s*:\s*['"]?(?:italic|oblique)|<em\b/g,
  /(?<![\w-])fontFamily\s*:\s*['"\x60]|@font-face\b|--font-(?:sans|reading|mono)\s*:/g,
  /(?<![\w-])font\s*:\s*(?!var\(|inherit\b)[a-zA-Z]/g,
  /(?<![\w-])(?:font-size|fontSize|line-height|lineHeight|letter-spacing|letterSpacing|font-weight|fontWeight)\s*:\s*['"]?-?(?:[\d.]+(?:px|rem)|[\d.]+(?![\w.])|bold)/g,
  /(?<![\w-])(?:font-family\s*:\s*(?!var\(|inherit\b)[\w"']|font\s*:\s*[\d.]+(?:px|rem))/g,
  /(?<![\w:-])font-(?:size|weight|family)=["'](?!var\()[\w\d.]+/g,
]
const reference = /var\((--(?:font|type|line-height|tracking|wordmark)-[\w-]+)/g
const problems = []
for (const file of files) {
  const source = read(file)
  for (const pattern of [...raw, reference]) {
    for (const match of source.matchAll(pattern)) {
      if (pattern === reference && definitions.has(match[1])) continue
      const line = source.slice(0, match.index).split('\n').length
      problems.push(file + ':' + line + ' ' + match[0])
    }
  }
}
assert.equal(problems.length, 0, 'Use public/fonts/typography.css\n' + problems.join('\n'))
console.log('Typography checks passed in', files.length, 'files across', roles.length, 'sizes and', sizes.size, 'presets.')

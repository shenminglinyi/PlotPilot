// node --experimental-strip-types scripts/test-prompt-tools.mjs
import assert from 'node:assert/strict'
import {
  excerpt, fieldsIn, fillText, matches, portablePrompt, previewFields, readBundle, sampleValues, searchIndex,
} from '../src/components/workbench/promptPlaza/promptTools.ts'

import { compareText } from '../src/components/workbench/promptPlaza/promptComparison.ts'

const fields = fieldsIn('{character_name} {{ chapter_text }} {chapter_text} {"other":1} {{ unknown | upper }}')
assert.deepEqual(fields.map(f => f.name), ['character_name', 'chapter_text'])
assert.equal(sampleValues(fields).chapter_text, excerpt)
assert.equal(fillText('{{ novel.title }}', { 'novel.title': '雾港来信' }), '雾港来信')
assert.equal(fillText('{ chapter_text }', {chapter_text:'正文'}), '正文')
assert.deepEqual(fieldsIn('', [{name:'_directives',value:{}}]), [])
assert.equal(fillText('{{ chapter_text }} {character_name}', sampleValues(fields)), excerpt + ' 林遥')
assert.equal(fillText('{first} {second} {other}', {first:'{second}', second:'$1'}), '{second} $1 {other}')
const complex = '{{ word | upper }} {% if word %} {"name":"category"} {constructor} {__proto__}'
assert.equal(fillText(complex, {}), complex)
assert.equal(fillText('{姓名}', {姓名:'林遥'}), '林遥')
assert.deepEqual(sampleValues([{name:'count', default:0}]), {count:'0'})

const definitions = Object.freeze([
  Object.freeze({name:'character_name', desc:'角色全名', required:true, type:'string'}),
  Object.freeze({name:'unused', required:true}),
])
const inputs = previewFields(
  '{chapter_text} {character_name} {chapter_text} {{ novel.title }} {{ locations[0].name }} {constructor} {__proto__} {{ skip | upper }}',
  definitions,
)
assert.deepEqual(inputs.map(f => f.desc), ['章节正文', '角色全名', '书名', 'locations[0].name', 'constructor', '__proto__'])
assert.equal(inputs[1].required, true)
assert.equal(fillText('{first} {second}', {first:'  \t', second:' 正文\n'}), '{first}  正文\n')
assert.equal(fillText('{"标题":"{{novel.title}}"}', sampleValues(inputs)), '{"标题":"雾港来信"}')

assert.equal(compareText('同一段', '同一段'), null)
for (const [before, after, removed, added] of [
  ['甲乙', '甲🛩乙', '', '🛩'],
  ['🏠家', '家', '🏠', ''],
  ['📖提纲\r\n正文', '📚大纲\r\n正文', '📖提', '📚大'],
  ['', '新建', '', '新建'],
  ['结束', '结束结束', '', '结束'],
]) {
  const diff = compareText(before, after)
  assert.equal(diff.clipped, false)
  for (const [part, expected, span] of [[diff.previous, before, removed], [diff.current, after, added]]) {
    assert.equal(part.highlight, span)
    assert.equal(part.before + part.highlight + part.after, expected)
  }
}
const long = '📚'.repeat(600)
const diff = compareText(long + '甲' + long, long + '乙' + long, 2)
assert.equal(diff.clipped, true)
assert.deepEqual(diff.current, {before:'…📚📚', highlight:'乙', after:'📚📚…'})

const draft = {
  name: '提取人物', user_template: '{chapter_text}', description: '有出处的动作', variables: fields,
  node_key: 'character-tool', tags: ['人设'], variable_names: ['chapter_text'],
  source: '/private/path', bindings: ['private'], values: {chapter_text:'不要导出试填内容'},
}
const index = searchIndex(draft)
assert.ok(matches(index, '人设  CHAPTER_TEXT'))
assert.ok(!matches(index, '人设 结局'))
const text = JSON.stringify(portablePrompt(draft.node_key, draft))
assert.doesNotMatch(text, /private|不要导出试填内容/)
const local = new Map([['character-tool', 'v1'], ['unrelated', 'v4']])
const parsed = readBundle(text, local)
local.set('character-tool', 'v2')
assert.deepEqual(parsed.versions, { 'character-tool': 'v1' })
assert.equal(parsed.conflicts, 1)
assert.equal(parsed.entries[0].text, '{chapter_text}')
assert.equal(readBundle(JSON.stringify({prompts:[{node_key:'old',system:'test'}]}), new Map()).conflicts, 0)
for (const bad of ['[]', 'bad', '{"prompts":[null]}', '{"prompts":[{"id":"a"}]}',
  JSON.stringify({prompts:[...parsed.prompts, ...parsed.prompts]})]) {
  assert.throws(() => readBundle(bad, new Map()))
}
console.log('Prompt search, local preview, comparison, portable export and conflict checks passed.')

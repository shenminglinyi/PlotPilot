// node --experimental-strip-types scripts/test-workbench.mjs
import assert from 'node:assert/strict'
import { suggestedBookTitle } from '../src/domain/bookTitle.ts'
import { assessment, contractFields, contractPayload, revealLabel } from '../src/domain/narrativeContract.ts'
import { WRITING_TABS, REFERENCE_TABS, resolveTabName, tabGroup } from '../src/constants/workbenchTabs.ts'
import { AUTOPILOT_WORKSPACE_TABS, useAutopilotWorkspaceStore } from '../src/stores/autopilotWorkspaceStore.ts'
import { createPinia } from 'pinia'

assert.equal(suggestedBookTitle('# 作品设定与扩写边界\n## 一、作品定位与目标容量\n**书名**：《归航》'), '归航')
assert.equal(suggestedBookTitle('参考《旧作》\n- **作品名称：**长夜航线'), '长夜航线')
assert.equal(suggestedBookTitle('类型：悬疑\n# 世界观\n梗概：铁轨的尽头没有车站。故事开始了'), '铁轨的尽头没有车站')
assert.equal(suggestedBookTitle('## 一、作品定位\n题材：科幻\n'), '未命名作品')
assert.equal([...suggestedBookTitle('🌙'.repeat(25))].length, 20)

assert.equal(resolveTabName(undefined), 'context')
assert.equal(resolveTabName('narrative-brief'), 'context')
assert.equal(resolveTabName('timeline'), 'story-evolution')
assert.equal(resolveTabName('character-soul'), 'sandbox')
for (const tab of WRITING_TABS) assert.equal(tabGroup(tab.name), 'writing')
for (const tab of REFERENCE_TABS) assert.equal(tabGroup(tab.name), 'reference')
assert.deepEqual(AUTOPILOT_WORKSPACE_TABS.map(t => t.id), ['cockpit', 'governance', 'dashboard'])
const workspace = useAutopilotWorkspaceStore(createPinia())
workspace.setTab('governance')
workspace.openMonitor()
assert.ok(workspace.operationsOpen)
workspace.openDag()
assert.equal(workspace.operationsSubview, 'dag')
workspace.operationsOpen = false
assert.equal(workspace.activeTab, 'governance')

const original = { title_promise: '归航', core_question: '谁在等他？', theme_anchors: ['家', '诺言'],
  forbidden_early_payoffs: ['地图', '身份'], reveal_budget: { phase: 2 } }
const draft = contractFields(original)
assert.deepEqual(contractPayload(draft, original), original)
draft.anchors = '家、 信任, 记忆，'
assert.deepEqual(contractPayload(draft, original).theme_anchors, ['家', '信任', '记忆'])
assert.deepEqual(original.theme_anchors, ['家', '诺言'])
assert.equal(assessment(null), '尚未评估')
assert.equal(assessment({ issues: [] }), '可继续')
assert.equal(assessment({ severity: 'high', issues: [{}] }), '高风险')
assert.equal(assessment({ should_pause_autopilot: true, issues: [{}] }), '需暂停处理')
assert.equal(revealLabel('hint'), '仅可暗示')
console.log('PASS workbench navigation, book titles, contract serialization and assessment states')

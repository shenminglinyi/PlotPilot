import assert from 'node:assert/strict'
import { MARKET_STYLE_PRESETS, matchPresetValue } from '../src/constants/marketStylePresets.ts'

const preset = MARKET_STYLE_PRESETS[0]
assert.equal(matchPresetValue(preset.body), preset.value)
assert.equal(matchPresetValue('修仙故事，拒绝打脸和升级套路'), null)
assert.equal(matchPresetValue(preset.body + '作者补充'), null)
assert.equal(matchPresetValue(''), null)

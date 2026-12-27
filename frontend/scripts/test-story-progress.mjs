import assert from 'node:assert/strict'
import { storyProgressPercent } from '../src/domain/storyProgress.ts'

for (const [fraction, percent] of [[undefined, 0], [NaN, 0], [-0.1, 0], [0, 0], [0.01, 1], [0.4, 40], [1, 100], [1.2, 100]]) {
  assert.equal(storyProgressPercent(fraction), percent)
}

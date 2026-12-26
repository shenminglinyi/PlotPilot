// node --experimental-strip-types scripts/test-shelf.mjs
import assert from 'node:assert/strict'
import { bookWindow, shelfLayout } from '../src/components/home/shelfLayout.ts'

for (const width of [0, 290, 420, 768, 980, 1440, 2160]) {
  for (const count of [1, 2, 3, 9, 10, 20, 100, 10000]) {
    const books = Array.from({ length: count }, (_, index) => 'book-' + index)
    for (const selected of [0, Math.floor(count / 2), count - 1]) {
      const { pitch, center, visible, fits } = shelfLayout(books, width, selected)
      const dots = bookWindow(books, selected, 9)
      assert.equal(dots.length, Math.min(count, 9))
      assert.ok(visible.length <= Math.ceil(width / 62) + 6)
      for (const group of [visible, dots]) {
        assert.equal(group.find(item => item.index === selected)?.book, books[selected])
        for (const { book, index } of group) assert.equal(books[index], book)
      }
      // 展开的封面宽约 210px，计入透视及悬停偏移。
      const offset = Math.abs(selected - center) * pitch
      assert.ok(offset <= Math.max(0, width / 2 - 116))
      if (fits) assert.equal(visible.length, count)
    }
  }
}
assert.deepEqual(shelfLayout([], 700, -1).visible, [])
assert.equal(shelfLayout(['a', 'b'], 980, -1).center, 0.5)
console.log('Book shelf layout checks passed.')

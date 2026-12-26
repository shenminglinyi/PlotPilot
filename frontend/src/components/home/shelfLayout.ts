// 封面展开后比书脊宽，两侧各让出一段空隙。
export const COVER_GAP = 88
const MIN_PITCH = 62
const MAX_PITCH = 100
const COVER_CLEARANCE = 154

export function bookWindow<T>(books: readonly T[], center: number, count: number) {
  const start = Math.max(0, Math.min(books.length - count, Math.round(center) - Math.floor(count / 2)))
  return books.slice(start, start + count).map((book, i) => ({ book, index: start + i }))
}

// 短书架整体居中。长书架仅在选中封面即将出界时平移，保留拖动及动画的缓冲区。
export function shelfLayout<T>(books: readonly T[], width: number, selected: number) {
  const available = width - 2 * COVER_GAP
  const pitch = Math.max(MIN_PITCH, Math.min(MAX_PITCH, available / Math.max(books.length, 1)))
  const fits = books.length * MIN_PITCH <= available
  const middle = (books.length - 1) / 2
  const edge = Math.max(0, (width / 2 - COVER_CLEARANCE) / pitch)
  const center = selected < 0 || fits ? middle : Math.min(selected + edge, Math.max(selected - edge, middle))
  const visible = bookWindow(books, center, Math.ceil(width / pitch) + 6)
  return { pitch, center, fits, visible }
}

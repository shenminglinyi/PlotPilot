export interface TextPart {
  before: string
  highlight: string
  after: string
}

// The changed span runs from the first differing character to the last. Trim only
// shared text, and split by code point so emoji never become broken surrogates.
export function compareText(previous: string, current: string, context = 90) {
  if (previous === current) return null
  const left = Array.from(previous)
  const right = Array.from(current)
  const limit = Math.min(left.length, right.length)
  let start = 0
  while (start < limit && left[start] === right[start]) start++
  let tail = 0
  while (tail < limit - start && left[left.length - 1 - tail] === right[right.length - 1 - tail]) tail++

  const clipped = start > context || tail > context
  function part(chars: string[]): TextPart {
    const end = chars.length - tail
    return {
      before: (start > context ? '…' : '') + chars.slice(Math.max(0, start - context), start).join(''),
      highlight: chars.slice(start, end).join(''),
      after: chars.slice(end, end + context).join('') + (tail > context ? '…' : ''),
    }
  }
  return { previous: part(left), current: part(right), clipped }
}

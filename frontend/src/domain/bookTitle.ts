const field = /^(?:作品名称|小说名(?:称)?|作品名|书名|标题)\s*[:：]\s*(.+)$/u
const bracketed = /《([^《》\r\n]{1,80})》/u

function plainText(line: string) {
  return line.replace(/^[\s#>*+\-]+/u, '').replace(/[*_~]/gu, '').trim()
}

/** 仅用于新建作品。书名字段优先于正文中提及的其他书名。 */
export function suggestedBookTitle(premise: string): string {
  const lines = premise.split(/\r?\n/u)
  for (const line of lines) {
    const value = plainText(line).match(field)?.[1]?.trim()
    if (value) return value.match(bracketed)?.[1]?.trim() || value
  }
  const name = premise.match(bracketed)?.[1]?.trim()
  if (name) return name

  for (const line of lines) {
    if (/^\s*(?:#{1,6}\s*|[一二三四五六七八九十]+[、.])/u.test(line)) continue
    const text = plainText(line).replace(/^(?:故事梗概|内容简介|梗概|简介|故事背景)\s*[:：]\s*/u, '')
    if (!text || /^[^，。！？\s]{1,12}[:：]/u.test(text)) continue
    const phrase = text.split(/[。！？\r\n]/u)[0].trim()
    if (phrase) return Array.from(phrase).slice(0, 20).join('')
  }
  return '未命名作品'
}

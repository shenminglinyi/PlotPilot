import type { Moment, StoryItem, StoryTask } from './api'

export function moment(at: Moment) {
  return '第 ' + at.act + ' 幕 · ' + (at.turn ? '行动 ' + at.turn : '开场')
}

export function taskState(task: StoryTask, ended: boolean) {
  if (task.state === 'done') return '已达成'
  if (task.state === 'failed') return '已失败'
  if (ended) return task.id === 'main' ? '未确认达成' : '未完成'
  return '进行中'
}

export function sealColor(name: string) {
  const colors = ['#ecb9a4', '#9dd4ce', '#d2b9fd', '#ebcd88', '#a4cbf2']
  const tone = Array.from(name).reduce((sum, letter) => sum + letter.charCodeAt(0), 0)
  return { '--seal': colors[tone % colors.length] }
}

export function itemAction(entry: StoryItem['history'][number]) {
  const who = entry.person
  return {
    gain: who ? who + ' 赠予' : '获得',
    use: '使用后保留',
    give: '已交给' + who,
    consume: '已用尽',
    lose: '已遗失',
  }[entry.op]
}

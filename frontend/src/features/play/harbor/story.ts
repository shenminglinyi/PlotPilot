import type { Choice, Run } from '../api'

export const art = (id: string) => '/images/play/fog/' + id + '.webp'
const endings: Record<string, string> = {
  home: 'home',
  empty: 'empty',
  witness: 'witness',
  rescue: 'rescue',
  wait: 'morning',
  loop: 'loop',
}
export const descriptions: Record<string, string> = {
  title: '雨幕中的雾港，一条小船正驶向灯塔',
  room: '雨衣女孩坐在桌前，桌上放着信和电台',
  radio: '夜色中的老式船台，刻度盘泛着橘光',
  child: '女孩在你的掌心敲出灯号',
  letter: '拆开的信放在海图上，旁边是钢笔',
  lamp: '船漂在两座航标间，引航灯开关就在眼前',
  home: '西堤上，母女紧紧拥抱',
  empty: '母亲望向空椅子，椅子上只剩一个发夹',
  rescue: '两艘船在海面上划出尾浪',
  witness: '笔录背面，孩子用铅笔画了三个人和灯塔',
  morning: '天边泛起金色，窗前摆着两只杯子',
  loop: '海上的船折成了一只纸船',
}

export interface Beat {
  image: string
  voice: string
  text: string
  time?: string
}
export function sceneBeats({ scene, source }: Run): Beat[] {
  const lines = scene.text.split(/\n+/).filter(Boolean)
  if (!scene.turn) {
    return [
      { image: 'room', voice: '林遥  ·  今夜值班', text: '投信口轻轻一响，又是一封明天寄来的信。' + lines[0] },
      {
        image: 'radio',
        voice: '老周  ·  守灯人',
        text: lines[1]?.split('“').pop()?.replace(/”$/, '') || lines[1],
      },
      { image: 'room', voice: '孩子', text: lines[2]?.split('“').pop()?.replace(/”$/, '') || lines[2] },
    ]
  }
  let image = scene.key === 'ask' ? 'child' : scene.key === 'read' ? 'letter' : 'radio'
  const beats: Beat[] = []
  for (const [i, line] of lines.entries()) {
    if (scene.ending) {
      image =
        scene.outcome === 'witness'
          ? ['home', 'morning', 'witness'][i] || 'witness'
          : endings[scene.outcome || ''] || 'title'
      const quoted = line.startsWith('“')
      const voice = quoted ? (image === 'empty' ? '母亲' : '铅笔字迹') : '林遥'
      if (quoted && image === 'empty' && line.includes('”她说，“')) {
        for (const part of line.split('”她说，“'))
          beats.push({ image, voice, text: part.replace(/^[“]|”$/g, '') })
      } else {
        const time = i && image === 'loop' ? '次日 02:00' : i && image === 'rescue' ? '破晓' : undefined
        beats.push({ image, voice, text: line, time })
      }
    } else if (i === 0 && ['ask', 'inspect', 'private', 'sign'].includes(scene.key) && line.endsWith('”')) {
      // Isolate the reply at the end of the paragraph, retaining any earlier quotation.
      const start = line.lastIndexOf('“')
      if (start > 0) {
        beats.push({ image, voice: source.role, text: line.slice(0, start) })
        beats.push({ image, voice: scene.key === 'ask' ? '孩子' : '老周', text: line.slice(start + 1, -1) })
      } else beats.push({ image, voice: source.role, text: line })
    } else if (i === 0 && scene.key === 'send' && line.startsWith('“')) {
      const end = line.indexOf('”')
      beats.push({ image, voice: '老周', text: line.slice(1, end) })
      beats.push({ image, voice: source.role, text: line.slice(end + 1) })
    } else {
      beats.push({ image, voice: i === 0 ? source.role : '雾港', text: line })
    }
  }
  if (scene.dispatch)
    beats.push({
      image: 'radio',
      voice: '老周  ·  回电',
      text: scene.dispatch.split('“').pop()?.replace(/”$/, '') || scene.dispatch,
    })
  return beats
}

export const channel: Record<string, string> = {
  private: '单线',
  public: '公频',
  sign: '署名',
  send: '单线',
  inspect: '单线',
  warn: '公频',
  listen: '监听',
  west: '西堤',
  close: '熄灯',
  east: '东堤',
}
export const airText: Record<string, string> = {
  private: '“老周，三短一长。别问是谁说的。”',
  public: '“孩子在我值班室。她说，用三短一长。”',
  send: '“老周，替我跑一趟，核实东堤浮标。”',
  inspect: '“老周，我报坐标，你对一下岸台测距。”',
  warn: '“各船注意，东堤浮标可能偏离航道。”',
  listen: '把频率调到船上，静听雾里的动静。',
  sign: '本人林遥，为西堤灯号担保。只报灯号，隐去孩子的位置。',
}
export const response: Record<string, string> = {
  ask: '你关掉对讲机，俯下身去听。',
  read: '封蜡裂开，纸张在灯下展开。',
  send: '马达声穿过雾，渐渐远了。',
  sign: '你把签好字的值班簿推到灯下。',
  listen: '接收机里响起了细碎的沙沙声。',
  west: '西堤 · 三短一长',
  east: '东堤 · 引航灯亮起',
  close: '灯灭了。正在呼叫救援艇。',
}

export function controls(scene: Run['scene']): Choice[] {
  return scene.choices.filter((c) => channel[c.id])
}

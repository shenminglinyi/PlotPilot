import { apiClient, initApiClient, resolveHttpUrl } from '@/api/config'
import { postGenerationStream } from '@/api/generationStream'

export const signed = (n: number) => (n > 0 ? '+' + n : String(n))
export const turnLimits = [0, 3, 4, 5, 6, 7, 8]
export type Mode = 'guided' | 'offline' | 'open'
export interface Book {
  id: string
  slug: string
  title: string
  chapters: { number: number; title: string }[]
}
export interface Library {
  books: Book[]
  model: string
  runs: {
    id: string
    title: string
    role: string
    turn: number
    ending: string
    updated_at: string
    sample: number
    mode: Mode
    act: number
    prior_ending?: string
    opening?: string
  }[]
}
export interface Chapter {
  novel_id: string
  number: number
  revision: string
  content: string
}
export interface PlayerProfile {
  role: string
  name: string
  gender: string
  age: string
  traits: string
  background: string
  portrait: string
}
export interface Setup {
  player?: PlayerProfile
  kind: 'sample' | 'chapter' | 'custom'
  mode: Mode
  novel_id?: string
  number?: number
  offset?: number
  revision?: string
  strict?: boolean
  goal?: string
  title?: string
  role?: string
  text?: string
  limit?: number
}
export interface Choice {
  id: string
  title: string
  hint: string
  locked: boolean
  icon: string
  event?: string
  delta?: Record<string, number>
  bonus?: boolean
  outcome?: GameBoard['result']
}
export interface GameBoard {
  cycle?: string
  background?: string
  meters: { name: string; value: number; change: number; at: number; rule: string }[]
  contacts: { name: string; relation?: string; trust?: number; change?: number; attitude?: string }[]
  opportunity?: string
  unlocked?: boolean
  used?: boolean
  result: '' | 'win' | 'loss'
}
export interface Clip {
  id: string
  action: string
  text: string
  dispatch: string
  ending: string
  turn: number
}
export type Vista = 'ink' | 'orbit' | 'city' | 'tide'
export interface DialogueLine {
  name: string
  text: string
}
export interface Preview {
  lines?: DialogueLine[]
  text: string
  vista?: Vista
}
export interface Moment {
  act: number
  turn: number
}
export interface StoryPerson {
  name: string
  relation: string
  present: boolean
  status: string
  intent: string
  location: string
  first: Moment | null
  last: Moment | null
  attitude: string
  trust: number
  change: number
  history: (Moment & { change: number; reason: string; phone?: boolean })[]
}
export interface StoryTask {
  id: string
  title: string
  owner: string
  kind: 'story' | 'talk' | 'trust' | 'clue'
  state: 'active' | 'done' | 'failed'
  condition: string
  stakes: string
  due: number
  evidence: string
  updated: number
}
export interface StoryBadge {
  id: string
  title: string
  condition: string
  earned: Moment | null
  progress: number
  target: number
}
export interface StoryItem {
  name: string
  kind: '工具' | '凭证' | '消耗品' | '纪念品' | '其他'
  held: boolean
  history: (Moment & {
    op: 'gain' | 'use' | 'give' | 'consume' | 'lose'
    person: string
    location: string
    quote: string
  })[]
}
export interface PlayerAttribute {
  name: string
  value: number
  change?: number
  reason?: string
  act?: number
  turn?: number
}
export interface PhoneLead {
  item?: string
  received?: boolean
  id: string
  kind: '约定' | '求助' | '线索' | '拒绝' | '警告' | '赠礼'
  name: string
  impact: string
}
export interface PhoneMessage extends Moment {
  gift?: { name: string; status: 'received' | 'accepted' | 'declined' }
  incoming?: boolean
  id?: string
  change?: number
  reason?: string
  lead?: PhoneLead
  name: string
  text: string
  reply: string
}
export interface CharacterDossier {
  traits: Record<'temperament' | 'drive' | 'boundary' | 'voice' | 'subtext' | 'example', string>
  ties: Record<string, string>
  mind: Record<'outlook' | 'knowledge' | 'plan', string>
  memories: string[]
  facts: string[]
}
export interface Journey {
  portraits?: Record<string, string>
  attributes?: PlayerAttribute[]
  inventory?: StoryItem[]
  messages?: PhoneMessage[]
  leads?: PhoneLead[]
  people: StoryPerson[]
  tasks: StoryTask[]
  badges: StoryBadge[]
  news: string[]
}
export interface Scene extends Clip {
  journey?: Journey
  lines?: DialogueLine[]
  board?: GameBoard
  vista?: Vista
  weather?: 'still' | 'rain' | 'snow' | 'fireflies'
  key: string
  parent: string
  time: string
  location: string
  prompt: string
  reason: string
  outcome?: string
  choices: Choice[]
  people: { name: string; status: string }[]
  clues: { title: string; who: string; detail: string }[]
  generated?: boolean
  fallback?: boolean
}
export interface Run {
  id: string
  mode: Mode
  version: number
  tokens: number
  limit: number
  source: {
    book: string
    chapter: string
    player?: Omit<PlayerProfile, 'role'>
    role: string
    goal: string
    text: string
    sample: boolean
    strict: boolean
    novel_id?: string
    number?: number
    offset?: number
    revision?: string
    story_id?: string
    prior?: { id: string; ending: string; node: string }
    act?: number
  }
  replays: string[]
  path: string[]
  clips: Clip[]
  scene: Scene
  history: Pick<Scene, 'key' | 'parent' | 'id' | 'turn' | 'action' | 'ending' | 'location' | 'time'>[]
}
export interface StoryAct {
  id: string
  act: number
  version: number
  origin: string
  history: Run['history']
}
export interface Mutation {
  operation: 'act' | 'finish' | 'resume' | 'clip' | 'unclip' | 'message' | 'player'
  player?: PlayerProfile
  recipient?: string
  gift?: string
  node_id?: string
  choice?: string
  text?: string
  request_id?: string
}

const wait = { timeout: 85000, silentGlobalFeedback: true }
const url = (id: string) => '/play/runs/' + encodeURIComponent(id)
export type LiveStory = { show: (preview: Preview) => void; controller: AbortController }

async function narrate(path: string, body: object, stream?: LiveStory): Promise<Run> {
  if (!stream) return apiClient.post<Run>(path, body, wait)
  await initApiClient()
  const abort = stream.controller
  const timeout = window.setTimeout(() => abort.abort(), wait.timeout)
  let saved: Run | undefined
  let failure: Error | undefined
  try {
    await postGenerationStream(
      resolveHttpUrl(`/api/v1${path}?stream=true`),
      JSON.stringify(body),
      {
        signal: abort.signal,
        onError: (message) => {
          failure = new Error(message)
        },
      },
      (data, event) => {
        if (event === 'preview') stream.show(data as unknown as Preview)
        if (event === 'failure')
          failure = Object.assign(new Error(String(data.detail)), { status: data.status })
        if (event === 'saved') saved = data as unknown as Run
        return !!failure || !!saved
      },
    )
    if (failure) throw failure
    if (abort.signal.reason === 'player') throw new Error('已停止等待。')
    if (!saved) throw new Error('本次等待时间过长，请重新读取进度。')
    return saved
  } finally {
    window.clearTimeout(timeout)
  }
}

export const play = {
  library: () => apiClient.get<Library>('/play/library'),
  source: (novel_id: string, number: number) =>
    apiClient.get<Chapter>('/play/source', { params: { novel_id, number } }),
  create: (data: Setup, stream?: LiveStory) => narrate('/play/runs', data, stream),
  storyline: (id: string) => apiClient.get<StoryAct[]>(url(id) + '/storyline'),
  character: (run: Run, name: string) =>
    apiClient.get<CharacterDossier>(url(run.id) + '/character', {
      params: { name, version: run.version },
      silentGlobalFeedback: true,
    }),
  resume: (id: string) => apiClient.get<Run>(url(id)),
  update: (r: Pick<Run, 'id' | 'version'>, change: Mutation, stream?: LiveStory) =>
    narrate(url(r.id), { version: r.version, ...change }, stream),
  propose: (r: Run, text: string) =>
    apiClient.post<{ choice: Choice | null; tokens: number }>(
      url(r.id) + '/proposal',
      { version: r.version, text },
      wait,
    ),
  sequel: (r: Run, goal: string, limit: number, stream?: LiveStory) =>
    narrate(url(r.id) + '/sequel', { version: r.version, goal, limit }, stream),
}
export const excerpt = (clip: Clip) => [clip.text, clip.dispatch].filter(Boolean).join('\n\n')

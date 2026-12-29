import type { Run, StoryAct } from './api'
import type { Edge, Node } from '@vue-flow/core'

type Point = StoryAct['history'][number] & { owner: StoryAct }

// A sequel is a child of a particular ending, not of that save's current cursor.
// Assign one lane to each leaf and centre each fork between its outer children.
export function storyTree(acts: StoryAct[], current: Run['scene']['id'], horizontal: boolean) {
  const points = new Map<string, Point>()
  const children = new Map<string, Point[]>()
  for (const owner of acts) {
    for (const entry of owner.history) {
      const point = { ...entry, parent: entry.parent || owner.origin, owner }
      points.set(entry.id, point)
      const list = children.get(point.parent) || []
      list.push(point)
      children.set(point.parent, list)
    }
  }
  const path = new Set<string>()
  for (let id = current; id && !path.has(id); id = points.get(id)?.parent || '') path.add(id)

  const nodes: Node<Point>[] = []
  const edges: Edge[] = []
  let lane = 0
  function visit(p: Point, depth: number): number {
    const lanes = children.get(p.id)?.map((c) => visit(c, depth + 1)) || []
    const index = lanes.length ? (lanes[0] + lanes[lanes.length - 1]) / 2 : lane++
    const position = horizontal ? { x: depth * 176, y: index * 128 } : { x: index * 170, y: depth * 89 }
    nodes.push({ id: p.id, type: 'moment', data: p, position })
    if (p.parent && points.has(p.parent)) {
      const lit = path.has(p.id)
      edges.push({
        id: p.id,
        source: p.parent,
        target: p.id,
        style: {
          stroke: lit ? 'var(--gold)' : '#829ba991',
          strokeWidth: lit ? 2 : 1.5,
          strokeDasharray: p.turn ? '' : '6 5',
        },
      })
    }
    return index
  }
  for (const point of points.values()) if (!points.has(point.parent)) visit(point, 0)
  nodes.reverse()
  return { nodes, edges, path, points }
}

import catalog from '../../../../shared/play/portraits.json'
import type { Journey } from './api'

// The same IDs and tags go to the narrator, the validator and this picker.
const urls = import.meta.glob<string>('./portraits/*.webp', { eager: true, import: 'default', query: '?no-inline' })
export const portraits = catalog.map(row => ({ ...row, url: urls['./portraits/' + row.id + '.webp'] }))
export const themes = [...new Set(portraits.map(p => p.theme))]
export const byId = new Map(portraits.map(p => [p.id, p]))

export function modelPortrait(journey: Journey | undefined, name: string) {
  const id = journey?.portraits?.[name || '我']
  return id ? byId.get(id) : undefined
}

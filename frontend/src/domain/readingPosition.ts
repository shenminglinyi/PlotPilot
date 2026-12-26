import { storageKeys } from '@/config/storageKeys'
import { readStorageJson, writeStorageJson } from '@/utils/storage'

export type ReadingPosition = { slug: string; chapter: number | null }

export function lastManuscript() {
  return readStorageJson<ReadingPosition | null>(storageKeys.lastManuscript, null)
}

export function rememberManuscript(slug: string, chapter: number | null) {
  if (slug) writeStorageJson(storageKeys.lastManuscript, { slug, chapter })
}

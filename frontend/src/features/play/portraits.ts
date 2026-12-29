import { computed, inject, provide, shallowReactive, ref, watch, type InjectionKey } from 'vue'
import type { Run } from './api'
import { byId, modelPortrait } from './portraitCatalog'

// The empty name is reserved for the player. Images stay on this device, outside story prompts and saves.
interface Choice { story: string; name: string; value: string }

async function access<T>(mode: IDBTransactionMode, operation: (store: IDBObjectStore) => IDBRequest<T>) {
  const db = await new Promise<IDBDatabase>((resolve, reject) => {
    const request = indexedDB.open('plotpilot-play-portraits', 1)
    request.onupgradeneeded = () => request.result.createObjectStore('choices', { keyPath: ['story', 'name'] })
    request.onerror = () => reject(request.error)
    request.onsuccess = () => resolve(request.result)
  })
  try {
    return await new Promise<T>((resolve, reject) => {
      const tx = db.transaction('choices', mode)
      const result = operation(tx.objectStore('choices'))
      tx.oncomplete = () => resolve(result.result)
      tx.onabort = () => reject(tx.error)
    })
  } finally {
    db.close()
  }
}

// Local uploads get an opaque reference. The cropped bytes never enter a run or a model request.
export async function storePlayerPortrait(value: string) {
  if (!value.startsWith('data:image/')) return value
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  const story = 'local-' + Array.from(bytes, n => n.toString(16).padStart(2, '0')).join('')
  await access('readwrite', store => store.put({ story, name: '', value }))
  return story
}

const image = (value: string) => byId.get(value)?.url ?? (value.startsWith('data:image/') ? value : '')

export function usePortraitImage(value: () => string) {
  const local = ref('')
  watch(value, async (id, _, onCleanup) => {
    local.value = ''
    if (!id.startsWith('local-')) return
    let current = true
    onCleanup(() => { current = false })
    try {
      const row = await access<Choice | undefined>('readonly', store => store.get([id, '']))
      if (current && row) local.value = image(row.value)
    } catch { /* Another browser may only have the reference. Show the text portrait there. */ }
  }, { immediate: true })
  return computed(() => image(value()) || local.value)
}

const key: InjectionKey<ReturnType<typeof providePortraits>> = Symbol('story-portraits')
export function providePortraits(run: () => Run) {
  // PlayStage is keyed by run id. A sequel retains the first act's gallery.
  const story = run().source.story_id || run().source.prior?.id || run().id
  const chosen = shallowReactive(new Map<string, string>())
  const loading = ref(true)
  const automatic = (name: string) => modelPortrait(run().scene.journey, name)
  const current = (name: string) =>
    (!name && run().source.player?.portrait) || chosen.get(name) || automatic(name)?.id || ''
  const playerImage = usePortraitImage(() => current(''))
  const picture = (name: string) => name ? image(current(name)) : playerImage.value
  if (run().scene.journey) {
    access<Choice[]>('readonly', store => store.getAll(IDBKeyRange.bound([story, ''], [story, []])))
      .then(rows => {
        for (const row of rows) if (image(row.value)) chosen.set(row.name, row.value)
      })
      .catch(() => { /* The model choice is still available from the story. */ })
      .finally(() => { loading.value = false })
  }
  async function save(name: string, value: string) {
    if (value) {
      await access('readwrite', store => store.put({ story, name, value }))
      chosen.set(name, value)
    } else {
      await access('readwrite', store => store.delete([story, name]))
      chosen.delete(name)
    }
  }
  const gallery = { current, automatic, picture, save, loading, chosen }
  provide(key, gallery)
  return gallery
}

export function usePortraits() {
  const gallery = inject(key)
  if (!gallery) throw new Error('角色头像需要在故事中使用')
  return gallery
}

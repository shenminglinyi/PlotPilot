import { ref } from 'vue'
import { useEventListener } from '@vueuse/core'
import { storageKeys } from '@/config/storageKeys'
import { readStorageJson, writeStorageJson } from '@/utils/storage'

function readKeys(key: string): string[] {
  const data = readStorageJson<unknown>(key, [])
  if (!Array.isArray(data)) return []
  return [...new Set(data.filter((entry): entry is string => typeof entry === 'string' && entry.length > 0))]
}

export function useToolPreferences() {
  const favorites = ref(readKeys(storageKeys.promptFavorites))
  const recent = ref(readKeys(storageKeys.promptRecent))

  // A remote update must not write back and trigger an event loop between windows.
  useEventListener(window, 'storage', event => {
    if (event.storageArea !== window.localStorage) return
    if (!event.key || event.key === storageKeys.promptFavorites) favorites.value = readKeys(storageKeys.promptFavorites)
    if (!event.key || event.key === storageKeys.promptRecent) recent.value = readKeys(storageKeys.promptRecent)
  })

  function bookmark(key: string) {
    const others = favorites.value.filter(id => id !== key)
    favorites.value = others.length === favorites.value.length ? [key, ...others] : others
    writeStorageJson(storageKeys.promptFavorites, favorites.value)
  }
  function remember(key: string) {
    if (recent.value[0] === key) return
    recent.value = [key, ...recent.value.filter(id => id !== key)].slice(0, 20)
    writeStorageJson(storageKeys.promptRecent, recent.value)
  }
  function forget(key: string) {
    if (favorites.value.includes(key)) bookmark(key)
    recent.value = recent.value.filter(id => id !== key)
    writeStorageJson(storageKeys.promptRecent, recent.value)
  }
  return { favorites, recent, bookmark, remember, forget }
}

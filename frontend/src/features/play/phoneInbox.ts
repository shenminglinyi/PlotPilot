import { computed } from 'vue'
import { useLocalStorage } from '@vueuse/core'
import type { Journey } from './api'

// Reading is a device preference. It must never create a story version or conflict with a send.
export function usePhoneInbox(journey: () => Journey | undefined) {
  const read = useLocalStorage<string[]>('plotpilot:play:phone:read', [])
  const unread = computed(() => {
    const known = new Set(read.value)
    return (journey()?.messages ?? []).filter(m => m.incoming && m.id && !known.has(m.id))
  })
  function markRead(name: string) {
    const ids = unread.value.flatMap(m => m.name === name && m.id ? [m.id] : [])
    if (ids.length) read.value = [...read.value, ...ids].slice(-2000)
  }
  return { unread, markRead }
}

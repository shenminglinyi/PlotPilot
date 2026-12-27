import { inject, type ComputedRef, type InjectionKey } from 'vue'

// Only the workbench provides this in-memory snapshot. It never goes into a template or local storage.
export const chapterPreview: InjectionKey<ComputedRef<{
  title: string
  number: number
  book: string
  content: string
} | null>> = Symbol('chapterPreview')

export function useChapterPreview() {
  return inject(chapterPreview, null)
}

import { defineStore } from 'pinia'
import { computed, ref, shallowRef } from 'vue'
import { storageKeys } from '@/config/storageKeys'
import { readStorageJson, readStorageString, writeStorageJson, writeStorageString } from '@/utils/storage'
import {
  FONT_SIZE_PRESETS, normalizeManuscript, readTypography,
  type FontSizePreset, type ManuscriptStyle,
} from '@/design/typography'

export const useFontSizeStore = defineStore('fontSize', () => {
  const root = document.documentElement
  const saved = readStorageString(storageKeys.fontSizePreset)
  const preset = ref<FontSizePreset>(FONT_SIZE_PRESETS.find(item => item.value === saved)?.value ?? 'medium')
  const manuscript = shallowRef(normalizeManuscript(readStorageJson<ManuscriptStyle | null>(storageKeys.manuscriptStyle, null)))

  function applyManuscript() {
    const { spacing, size } = manuscript.value
    root.dataset.readingSpacing = spacing
    if (size) root.style.setProperty('--reading-size', size + 'px')
    else root.style.removeProperty('--reading-size')
  }

  function setManuscript(patch: Partial<ManuscriptStyle>) {
    manuscript.value = normalizeManuscript({ ...manuscript.value, ...patch })
    applyManuscript()
    writeStorageJson(storageKeys.manuscriptStyle, manuscript.value)
  }

  function setPreset(value: FontSizePreset) {
    root.dataset.fontSize = value
    preset.value = value
    writeStorageString(storageKeys.fontSizePreset, value)
  }

  applyManuscript()
  root.dataset.fontSize = preset.value
  const metrics = computed(() => {
    // 依赖档位而非窗口尺寸或编辑内容，整套样式只解析一次。
    const current = preset.value
    return { preset: current, ...readTypography(getComputedStyle(root)) }
  })
  const chart = computed(() => {
    const type = metrics.value
    return {
      fontFamily: type.sans,
      caption: parseFloat(type.caption),
      label: parseFloat(type.label),
      body: parseFloat(type.body),
      section: parseFloat(type.section),
      page: parseFloat(type.page),
      strong: Number(type.strong),
    }
  })
  return { preset, metrics, chart, manuscript, setPreset, setManuscript }
})

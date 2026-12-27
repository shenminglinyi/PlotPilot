export const FONT_SIZE_PRESETS = [
  { value: 'small', label: '较小' },
  { value: 'medium', label: '默认' },
  { value: 'large', label: '较大' },
  { value: 'xlarge', label: '特大' },
] as const

export type FontSizePreset = typeof FONT_SIZE_PRESETS[number]['value']

export const readingSizes = [16, 18, 20, 22] as const
export interface ManuscriptStyle {
  spacing: 'compact' | 'normal' | 'relaxed'
  size: typeof readingSizes[number] | null
}

export function normalizeManuscript(value: Partial<ManuscriptStyle> | null): ManuscriptStyle {
  return {
    spacing: value?.spacing === 'compact' || value?.spacing === 'relaxed' ? value.spacing : 'normal',
    size: value?.size && readingSizes.includes(value.size) ? value.size : null,
  }
}

/** 仅切换档位时取一次 CSS 快照。Naive UI 和 Canvas 需要具体尺寸，不能直接使用 var()。 */
export function readTypography(style: Pick<CSSStyleDeclaration, 'getPropertyValue'>) {
  const token = (name: string) => style.getPropertyValue('--' + name).trim()
  const size = (role: string) => token('font-size-' + role)
  const scale = Number(token('app-font-scale'))
  return {
    // Missing or malformed stylesheet tokens must not collapse application controls.
    scale: Number.isFinite(scale) && scale > 0 ? scale : 1,
    sans: token('font-sans'),
    mono: token('font-mono'),
    regular: token('font-weight-body'),
    strong: token('font-weight-strong'),
    leading: token('line-height-ui'),
    caption: size('caption'),
    label: size('label'),
    body: size('body'),
    section: size('section'),
    title: size('title'),
    heading: size('heading'),
    page: size('page'),
    display: size('display'),
  }
}

export type Typography = ReturnType<typeof readTypography>

import { Mountain, Processor, Search, Grid, Sparkles, InkNib, Quill } from './index'

const styleIcons = {
  xianxia_hot: Mountain, cyberpunk: Processor, mystery: Search,
  urban_power: Grid, xuanhuan_epic: Sparkles, romance_sweet: InkNib,
}

export function styleIcon(value?: string | null) {
  return styleIcons[value as keyof typeof styleIcons] ?? Quill
}

import { Display, Quill, Helm, Processor, About } from '@/components/icons'
import type { Component } from 'vue'

/** 懒加载分区面板（便于 code-splitting） */
export type SettingsSectionLoader = () => Promise<{ default: Component }>

export interface AppSettingsSectionMeta {
  id: string
  label: string
  icon: Component
  /** 显示在右侧面板顶部的短说明 */
  description?: string
  /** 越小越靠前 */
  order: number
  component: SettingsSectionLoader
}

const registry: AppSettingsSectionMeta[] = [
  {
    id: 'appearance',
    icon: Display,
    label: '外观与显示',
    description: '配色主题、界面字号与实时预览',
    order: 10,
    component: () => import('@/components/settings/sections/ThemeAppearanceSection.vue'),
  },
  {
    id: 'writing',
    icon: Quill,
    label: '写作偏好',
    description: '按作品设置每章目标字数、章节计数与正文排版',
    order: 20,
    component: () => import('@/components/settings/sections/WritingDisplaySection.vue'),
  },
  {
    id: 'autopilot-writing',
    icon: Helm,
    label: '全托管控制',
    description: '按作品设置自动审阅规则和创作阶段的切换条件',
    order: 30,
    component: () => import('@/components/settings/sections/AutopilotWritingPrefsSection.vue'),
  },
  {
    id: 'engine',
    icon: Processor,
    label: '模型引擎',
    description: '配置写作、批量处理与知识抽取使用的模型',
    order: 40,
    component: () => import('@/components/workbench/LLMControlPanel.vue'),
  },
  {
    id: 'about',
    icon: About,
    label: '关于墨枢',
    description: '产品署名、团队信息与直播入口',
    order: 90,
    component: () => import('@/components/settings/sections/AboutBrandSection.vue'),
  },
]

/**
 * 注册或覆盖设置分区（插件 / 后续功能包可调用此方法扩充界面）
 */
export function registerAppSettingsSection(meta: AppSettingsSectionMeta): void {
  const i = registry.findIndex((s) => s.id === meta.id)
  if (i >= 0) registry[i] = meta
  else registry.push(meta)
  registry.sort((a, b) => a.order - b.order)
}

export function getAppSettingsSections(): AppSettingsSectionMeta[] {
  return registry.slice().sort((a, b) => a.order - b.order)
}

export function isRegisteredSettingsSectionId(id: string): boolean {
  return registry.some((s) => s.id === id)
}

export const DEFAULT_SETTINGS_SECTION_ID = 'appearance' as const

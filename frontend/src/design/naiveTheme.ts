import { shallowRef } from 'vue'
import type { ConfigProviderProps, GlobalThemeOverrides } from 'naive-ui'
import { NAIVE_DENSITY_BASE as base } from './layoutDensity'
import type { Typography } from './typography'

// 异常通知由独立 Vue 根节点渲染，必须与主窗口共用同一份配置。
export const uiProviderProps = shallowRef<ConfigProviderProps>({})

/** 控件几何尺寸等比缩放，文字取整像素标尺。组件内置的独立字号在这里覆盖。 */
export function naiveShapeOverrides(type: Typography): GlobalThemeOverrides {
  const px = (value: number) => Math.round(value * type.scale) + 'px'
  const radius = px(base.borderRadius)
  const scrollbar = px(base.scrollbarWidth)
  return {
    common: {
      fontFamily: type.sans,
      fontFamilyMono: type.mono,
      fontWeight: type.regular,
      fontWeightStrong: type.strong,
      lineHeight: type.leading,
      fontSize: type.body,
      fontSizeMini: type.caption,
      fontSizeTiny: type.caption,
      fontSizeSmall: type.label,
      fontSizeMedium: type.body,
      fontSizeLarge: type.section,
      fontSizeHuge: type.title,
      heightMini: px(18),
      heightTiny: px(24),
      heightSmall: px(30),
      heightMedium: px(base.heightMedium),
      heightLarge: px(42),
      heightHuge: px(48),
      borderRadius: radius,
      borderRadiusSmall: px(base.borderRadiusSmall),
    },
    Card: {
      borderRadius: px(base.cardBorderRadius),
      paddingMedium: px(base.cardPaddingMedium),
      titleFontSizeSmall: type.section,
      titleFontSizeMedium: type.title,
      titleFontSizeLarge: type.title,
      titleFontSizeHuge: type.heading,
    },
    Tabs: {
      tabFontSizeSmall: type.label,
      tabFontSizeMedium: type.body,
      tabFontSizeLarge: type.section,
      tabFontWeightActive: type.strong,
    },
    Form: {
      labelFontSizeTopSmall: type.label,
      labelFontSizeTopMedium: type.body,
      labelFontSizeTopLarge: type.section,
      labelFontSizeLeftSmall: type.label,
      labelFontSizeLeftMedium: type.body,
      labelFontSizeLeftLarge: type.section,
      feedbackFontSizeSmall: type.caption,
      feedbackFontSizeMedium: type.label,
      feedbackFontSizeLarge: type.body,
    },
    Dialog: { titleFontSize: type.title },
    Drawer: { bodyPadding: '0', titleFontSize: type.title },
    Message: { fontSize: type.body },
    Notification: {
      titleFontSize: type.section,
      descriptionFontSize: type.label,
      metaFontSize: type.caption,
    },
    Statistic: {
      labelFontSize: type.label,
      valueFontSize: type.page,
      valueFontWeight: type.strong,
    },
    Steps: {
      stepHeaderFontSizeSmall: type.body,
      stepHeaderFontSizeMedium: type.section,
      indicatorIndexFontSizeSmall: type.label,
      indicatorIndexFontSizeMedium: type.body,
    },
    Result: {
      titleFontSizeSmall: type.title,
      titleFontSizeMedium: type.heading,
      titleFontSizeLarge: type.page,
      titleFontSizeHuge: type.display,
      fontSizeSmall: type.label,
      fontSizeMedium: type.body,
      fontSizeLarge: type.section,
      fontSizeHuge: type.title,
    },
    Button: { borderRadiusMedium: radius },
    Input: { borderRadius: radius },
    Scrollbar: { width: scrollbar, height: scrollbar, borderRadius: px(3) },
    DataTable: { borderRadius: radius, thFontWeight: type.strong },
    Tag: { borderRadius: px(5) },
    Progress: { railBorderRadius: px(3), fillBorderRadius: px(3) },
    Alert: { border: 'none' },
  }
}

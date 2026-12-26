# PlotPilot 排版规范

[typography.css](../../public/fonts/typography.css) 是字体、字号、字重和行距的唯一标尺。主应用、启动页和独立文档在首屏加载它。字号栏显示默认档，其他档由同一份样式表给出。

| 角色 | 默认字号 | 用途 |
| --- | --- | --- |
| caption | 12 px | 时间、字数、辅助标记 |
| label | 13 px | 字段、次级操作、图表标签 |
| body | 14 px | 界面说明、列表、常规按钮 |
| section | 16 px | 分组、侧栏面板、编辑区标题 |
| title | 18 px | 弹窗标题、默认手稿字号 |
| heading | 20 px | 模块标题、书封 |
| page | 24 px | 页面标题 |
| display | 32 px | 首页重点书名、大数字 |

- 优先使用 `font: var(--type-section)` 等完整样式。需要保留组件原有字重或字体时，只设置 `font-size: var(--font-size-label)`。小号说明和标签也可用 `.pp-text-caption`、`.pp-text-label`。
- 界面、正文、品牌字标、书名和图表默认统一用本地 Noto Sans SC。缺少该字体时按同一顺序回退到思源黑体、微软雅黑 UI 或苹方。保留原图形 Logo，无需联网加载字体。
- 标题靠字重划分层级，说明文字靠颜色区分。界面使用正体，统计数字用 `.numeric`，代码、标识符和日志用 `--type-code`。
- 正文用 `--type-manuscript` 与 `--tracking-prose`，宽度参考 `--pp-reading-width`。正文可独立调整字号和行距。字体自动生效，忽略旧版保存的字体选项。
- 面板预览通过局部 `data-font-size` 复用档位。界面档位的每一级均使用整数像素。容器允许换行或省略，数值与单位保持在一起。
- [naiveTheme.ts](naiveTheme.ts) 通过 [typography.ts](typography.ts) 的 CSS 快照给组件库传值。图表用 `useFontSizeStore().chart`，SVG 优先继承父级字体。仅在档位变化时重新取值。
- `npm run check:typography` 检查标尺档位顺序、未定义变量和硬编码。该检查随构建运行。修改后用窄窗和特大档检查长书名、目录、表单及正文预览，再切换主题检查对比度。

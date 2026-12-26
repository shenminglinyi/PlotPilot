// 在首屏绘制前运行，和 themeStore 的 storageKeys.themeMode 保持一致。
try {
  const size = localStorage.getItem('plotpilot-font-size-preset')
  if (size) document.documentElement.dataset.fontSize = size
  const mode = localStorage.getItem('plotpilot-theme-mode')
  const dark = mode === 'dark' || mode === 'anchor' || (mode === 'auto' && matchMedia('(prefers-color-scheme: dark)').matches)
  if (dark) {
    document.documentElement.classList.add('dark')
    document.documentElement.dataset.theme = mode === 'anchor' ? 'anchor' : 'dark'
  }
} catch {
  // 存储不可用时使用默认浅色主题。
}

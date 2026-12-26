import { ServiceUnavailable } from './api/localService'
import { createPaperFlight } from './startup/paperFlight'
import { isTauriRuntime } from './utils/tauriRuntime'

const flight = createPaperFlight()
const splash = document.getElementById('boot-splash')!
const status = document.getElementById('boot-status')!
const detail = document.getElementById('boot-detail')!
const retry = document.getElementById('boot-retry') as HTMLButtonElement

function showStatus(text: string, hint = '') {
  status.textContent = text
  detail.textContent = hint
  detail.hidden = !hint
}

function dismiss() {
  const duration = flight.flyAway()
  const app = document.getElementById('app')!
  function reveal() {
    app.removeAttribute('inert')
    splash.setAttribute('aria-hidden', 'true')
    splash.dataset.state = 'ready'
    if (!duration) splash.remove()
    else setTimeout(() => splash.remove(), 200)
  }

  // 工作台已在背后加载。飞机出画后再交还交互，避免点到遮挡的书架按钮。
  if (duration) setTimeout(reveal, duration)
  else reveal()
}

async function start() {
  if (splash.dataset.state === 'loading') return
  splash.dataset.state = 'loading'
  flight.play()
  retry.hidden = true
  showStatus(isTauriRuntime() ? '正在启动本地服务' : '正在打开工作台')
  let connecting = false
  let slowTimer: ReturnType<typeof setTimeout> | undefined
  try {
    const { initApiClient, mountWorkspace } = await import('./main')
    connecting = isTauriRuntime()
    if (connecting) {
      slowTimer = setTimeout(() => showStatus('正在等待本地服务响应', '首次启动可能需要一些时间。'), 7000)
    }
    await initApiClient()
    connecting = false
    clearTimeout(slowTimer)
    showStatus('正在打开工作台')
    await mountWorkspace()
    dismiss()
  } catch (error) {
    clearTimeout(slowTimer)
    console.error('[Startup]', error)
    flight.pause()
    splash.dataset.state = 'error'
    if (connecting) {
      showStatus('暂时无法连接本地服务', error instanceof ServiceUnavailable ? error.message : '请重试。若仍无法启动，请关闭并重新打开 PlotPilot。')
      retry.textContent = '重新连接'
      retry.onclick = start
    } else {
      showStatus('工作台加载失败', '请重新加载。如果问题持续，请检查安装文件是否完整。')
      retry.textContent = '重新加载'
      retry.onclick = () => window.location.reload()
    }
    retry.hidden = false
    retry.focus({ preventScroll: true })
  }
}

void start()

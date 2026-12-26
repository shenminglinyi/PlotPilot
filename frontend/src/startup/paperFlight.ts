type Pose = { x: number; y: number; pitch: number; bank: number; scale: number }

// 以画面比例定位机身，俯仰角、滚转角用弧度表示。
export function glide(seconds: number): Pose {
  const rise = Math.exp(-2.2 * seconds)
  return {
    x: .54 - .29 * rise + .027 * Math.sin(seconds * 1.3),
    y: .56 + .09 * rise - .021 * Math.sin(seconds * 2),
    pitch: -.16 - .13 * rise - .085 * Math.cos(seconds * 2),
    bank: .43 + .15 * Math.sin(seconds * 1.75),
    scale: 1 - .33 * rise + .035 * Math.sin(seconds * 1.3),
  }
}

// 从任意滑翔位置平滑加速。先越过字标右侧，再抬头爬升。
export function depart(from: Pose, progress: number): Pose {
  const t = progress * progress
  return {
    x: from.x + (1.13 - from.x) * t,
    y: from.y - .08 * t - .42 * t * t,
    pitch: from.pitch - .67 * t,
    bank: from.bank + .27 * Math.sin(progress * Math.PI),
    scale: from.scale * (1 - .46 * t),
  }
}

const FLY_OUT_MS = 640

export function createPaperFlight() {
  const node = (id: string) => document.getElementById('flight-' + id)!
  const plane = node('plane')
  const left = node('left')
  const right = node('right')
  const keel = node('keel')
  const fold = node('fold')
  const trail = node('trail')
  const wake = node('wake')
  const reduced = matchMedia('(prefers-reduced-motion: reduce)')
  let width = window.innerWidth
  let height = window.innerHeight
  let frame = 0
  let elapsed = 0
  let pose = glide(0)
  let paused = true

  function render(p: Pose, time: number) {
    const x = p.x * width
    const y = p.y * height
    const size = Math.min(width / 1520, height / 830, 1.45) * p.scale
    // 两片折纸翼、龙骨沿同一条折线旋转，投影后分别绘制亮面与阴影。
    const wing = 64 * Math.sin(p.bank)
    const depth = 64 * Math.cos(p.bank)
    const fin = 36 * Math.cos(p.bank)
    left.setAttribute('d', `M94 0L${-72 - depth * .29} ${-wing - 7}L-44 0Z`)
    keel.setAttribute('d', `M94 0L-44 0L-36 ${fin}Z`)
    fold.setAttribute('d', `M94 0L-36 ${fin}L-22 ${fin * .41}Z`)
    right.setAttribute('d', `M94 0L-44 0L${-84 + depth * .29} ${wing - 3}Z`)
    plane.setAttribute('transform', `translate(${x} ${y}) rotate(${p.pitch * 180 / Math.PI}) scale(${size})`)

    const tailX = x - 56 * size * Math.cos(p.pitch)
    const tailY = y - 56 * size * Math.sin(p.pitch)
    const span = Math.min(width * .43, height * .78)
    const swell = height * (.046 + .012 * Math.sin(time * 2))
    const startX = tailX - span
    const startY = height * .61
    trail.setAttribute('x1', String(startX))
    trail.setAttribute('x2', String(tailX))
    wake.setAttribute('stroke-dashoffset', String((time * 42) % 15))
    wake.setAttribute('d', [
      'M', startX, startY,
      'C', startX + span * .36, startY - swell * 2.7,
      tailX - span * .38, tailY - Math.tan(p.pitch) * span * .38 + swell * .4,
      tailX, tailY,
    ].join(' '))
  }

  function pause() {
    paused = true
    cancelAnimationFrame(frame)
  }

  function play() {
    pause()
    paused = false
    wake.style.opacity = ''
    if (reduced.matches) {
      pose = glide(2)
      render(pose, 0)
      return
    }
    const start = performance.now() - elapsed * 1000
    function step(now: number) {
      elapsed = Math.max(0, (now - start) / 1000)
      pose = glide(elapsed)
      render(pose, elapsed)
      frame = requestAnimationFrame(step)
    }
    step(performance.now())
  }

  function resize() {
    width = window.innerWidth
    height = window.innerHeight
    render(pose, elapsed)
  }

  function motionChanged() {
    if (!paused) play()
  }

  function flyAway(): number {
    pause()
    window.removeEventListener('resize', resize)
    reduced.removeEventListener('change', motionChanged)
    if (reduced.matches || document.hidden) return 0
    const start = performance.now()
    function step(now: number) {
      const t = Math.min(1, Math.max(0, (now - start) / FLY_OUT_MS))
      render(depart(pose, t), elapsed + t)
      wake.style.opacity = String(1 - t * t)
      if (t < 1) frame = requestAnimationFrame(step)
    }
    frame = requestAnimationFrame(step)
    return FLY_OUT_MS
  }

  window.addEventListener('resize', resize)
  reduced.addEventListener('change', motionChanged)
  return { play, pause, flyAway }
}

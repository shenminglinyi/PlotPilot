import { onBeforeUnmount, ref, watch } from 'vue'

// Non-musical field effects. No downloads, no autoplay before a gesture.
export function useHarborSound() {
  const enabled = ref(localStorage.getItem('fog.sound') !== 'off')
  let ctx: AudioContext | undefined
  let output: GainNode
  let noise: AudioBuffer
  function unlock() {
    if (!enabled.value || !window.AudioContext) return
    if (ctx) {
      if (ctx.state === 'suspended') void ctx.resume()
      return
    }
    ctx = new AudioContext()
    output = ctx.createGain()
    output.gain.value = 0.48
    output.connect(ctx.destination)
    noise = ctx.createBuffer(1, 6 * ctx.sampleRate, ctx.sampleRate)
    const samples = noise.getChannelData(0)
    for (let i = 0; i < samples.length; i++) samples[i] = Math.random() * 2 - 1
    // A distant rolling surf under a finer band of rain.
    for (const [hz, volume] of [
      [270, 0.23],
      [2900, 0.033],
    ] as const) {
      const wind = ctx.createBufferSource()
      wind.buffer = noise
      wind.loop = true
      const filter = ctx.createBiquadFilter()
      filter.frequency.value = hz
      const mix = ctx.createGain()
      mix.gain.value = volume
      wind.connect(filter).connect(mix).connect(output)
      wind.start()
      const swell = ctx.createOscillator()
      swell.frequency.value = hz === 270 ? 0.13 : 0.073
      const depth = ctx.createGain()
      depth.gain.value = volume * 0.34
      swell.connect(depth).connect(mix.gain)
      swell.start()
    }
  }
  function effect(kind: 'horn' | 'click' | 'signal' | 'static') {
    if (!enabled.value || !ctx) return
    const c = ctx
    function pulse(offset: number, duration: number, hz: number, level: number) {
      const at = c.currentTime + offset
      const mix = c.createGain()
      const node = hz ? c.createOscillator() : c.createBufferSource()
      if ('frequency' in node) node.frequency.value = hz
      else node.buffer = noise
      mix.gain.setValueAtTime(0, at)
      mix.gain.linearRampToValueAtTime(level, at + duration * 0.18)
      mix.gain.exponentialRampToValueAtTime(0.0001, at + duration)
      node.connect(mix).connect(output)
      node.start(at)
      node.stop(at + duration + 0.02)
    }
    if (kind === 'horn') {
      pulse(0, 3.4, 116, 0.21)
      pulse(0.04, 2.8, 118, 0.085)
      pulse(0.05, 2.3, 232, 0.035)
    } else if (kind === 'signal') {
      for (let i = 0; i < 4; i++) pulse(i * 0.4, i === 3 ? 1.02 : 0.23, 650, 0.08)
    } else if (kind === 'static') pulse(0, 0.4, 0, 0.09)
    else {
      pulse(0, 0.05, 0, 0.085)
      pulse(0, 0.085, 440, 0.075)
    }
  }
  watch(enabled, (value) => {
    localStorage.setItem('fog.sound', value ? 'on' : 'off')
    if (value) unlock()
    if (ctx) output.gain.setTargetAtTime(value ? 0.48 : 0, ctx.currentTime, 0.025)
  })
  function visibility() {
    if (!ctx) return
    if (document.hidden) void ctx.suspend()
    else if (enabled.value) void ctx.resume()
  }
  document.addEventListener('visibilitychange', visibility)
  onBeforeUnmount(() => {
    document.removeEventListener('visibilitychange', visibility)
    void ctx?.close()
  })
  return { enabled, unlock, effect }
}

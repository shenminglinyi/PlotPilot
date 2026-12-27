/** The narrative engine supplies a fraction, unlike the top bar's completion_rate. */
export function storyProgressPercent(fraction: number | null | undefined): number {
  if (typeof fraction !== 'number' || !Number.isFinite(fraction)) return 0
  return Math.round(Math.max(0, Math.min(1, fraction)) * 100)
}

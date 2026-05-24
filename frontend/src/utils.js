export function fmtM(val, { sign = false } = {}) {
  if (val == null) return '—'
  const n = Number(val)
  if (isNaN(n)) return '—'
  const abs = Math.abs(n).toFixed(1)
  if (sign) return (n >= 0 ? '+' : '-') + '$' + abs + 'M'
  return '$' + abs + 'M'
}

export function fmtGrade(val) {
  if (val == null) return '—'
  return Number(val).toFixed(1)
}

export function fmtPct(val, { decimals = 1 } = {}) {
  if (val == null) return '—'
  return Number(val).toFixed(decimals) + '%'
}

export function fmtNum(val, decimals = 1) {
  if (val == null) return '—'
  return Number(val).toFixed(decimals)
}

export function surplusClass(val) {
  if (val == null) return 'surplus-neutral'
  const n = Number(val)
  if (n > 5) return 'surplus-strong-pos'
  if (n > 0.5) return 'surplus-pos'
  if (n < -5) return 'surplus-strong-neg'
  if (n < -0.5) return 'surplus-neg'
  return 'surplus-neutral'
}

export function gradeClass(val) {
  if (val == null) return 'grade-low'
  const n = Number(val)
  if (n >= 80) return 'grade-elite'
  if (n >= 70) return 'grade-good'
  if (n >= 60) return 'grade-mid'
  return 'grade-low'
}

export function parseConfidence(tier) {
  if (!tier) return 'low'
  const t = tier.toLowerCase()
  if (t.startsWith('high')) return 'high'
  if (t.startsWith('med')) return 'medium'
  return 'low'
}

export function confidenceLabel(tier) {
  const c = parseConfidence(tier)
  return c.charAt(0).toUpperCase() + c.slice(1)
}

export function positionSide(source) {
  if (source === 'offense') return 'Offense'
  if (source === 'defense') return 'Defense'
  if (source === 'ol') return 'O-Line'
  if (source === 'preview_2026') return '2026 Preview'
  if (source === 'player_index') return 'Index'
  if (source === 'draft_prospect') return 'Draft Prospect'
  return source || '—'
}

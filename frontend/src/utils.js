export function fmtPct(val, { decimals = 1 } = {}) {
  if (val == null) return '—'
  return Number(val).toFixed(decimals) + '%'
}

export function fmtNum(val, decimals = 1) {
  if (val == null) return '—'
  return Number(val).toFixed(decimals)
}

export function sourceLabel(source) {
  if (source === 'preview_2026') return '2026 Preview'
  if (source === 'player_index') return 'NFL Player'
  if (source === 'draft_prospect') return '2026 Draft Class'
  return source || '—'
}

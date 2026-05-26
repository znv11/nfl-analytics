const BASE = '/api'

async function req(path) {
  try {
    const res = await fetch(BASE + path)
    if (!res.ok) {
      const body = await res.json().catch(() => ({}))
      const message = body.detail || `Error ${res.status}`
      return { data: null, error: { message, status: res.status } }
    }
    return { data: await res.json(), error: null }
  } catch (e) {
    return { data: null, error: { message: 'Network error — is the API running?', status: 0 } }
  }
}

export function fetchPlayer(name) {
  return req(`/player/${encodeURIComponent(name)}`)
}

export function searchPlayers(query, limit = 8) {
  const p = new URLSearchParams()
  p.set('q', query)
  p.set('limit', limit)
  return req(`/players/search?${p}`)
}

export function fetchTeam(abbr, { season = 2026 } = {}) {
  const p = new URLSearchParams()
  p.set('season', season)
  return req(`/team/${encodeURIComponent(abbr)}?${p}`)
}

export function fetchRankings({ position, side, team, minConfidence, season = 2024, limit = 100 } = {}) {
  const p = new URLSearchParams()
  if (position) p.set('position', position)
  if (side) p.set('side', side)
  if (team) p.set('team', team)
  if (minConfidence) p.set('min_confidence', minConfidence)
  p.set('season', season)
  p.set('limit', limit)
  return req(`/rankings?${p}`)
}

export function fetchInternalRankings({ position, team, currentOnly = true, limit = 100 } = {}) {
  const p = new URLSearchParams()
  if (position) p.set('position', position)
  if (team) p.set('team', team)
  p.set('current_only', currentOnly)
  p.set('limit', limit)
  return req(`/internal-rankings?${p}`)
}

export function fetchRookies({ position, draftYear, mode, limit = 500 } = {}) {
  const p = new URLSearchParams()
  if (position) p.set('position', position)
  if (mode) p.set('mode', mode)
  if (draftYear) p.set('draft_year', draftYear)
  p.set('limit', limit)
  return req(`/rookies?${p}`)
}

export function fetchTeams({ season = 2026 } = {}) {
  const p = new URLSearchParams()
  p.set('season', season)
  return req(`/teams?${p}`)
}

export function fetchPreviewPlayers({ bucket = 'watchlist', position, team, limit = 250 } = {}) {
  const p = new URLSearchParams()
  p.set('bucket', bucket)
  if (position) p.set('position', position)
  if (team) p.set('team', team)
  p.set('limit', limit)
  return req(`/preview/players?${p}`)
}

export function fetchHealth() {
  return req('/health')
}

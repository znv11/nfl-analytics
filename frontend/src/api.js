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
  } catch {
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

export function fetchTeam(abbr) {
  return req(`/team/${encodeURIComponent(abbr)}`)
}

export function fetchRookies({ position, draftYear, limit = 500 } = {}) {
  const p = new URLSearchParams()
  if (position) p.set('position', position)
  if (draftYear) p.set('draft_year', draftYear)
  p.set('limit', limit)
  return req(`/rookies?${p}`)
}

export function fetchTeams() {
  return req('/teams')
}

export function fetchPreviewPlayers({ bucket = 'watchlist', position, team, limit = 250 } = {}) {
  const p = new URLSearchParams()
  p.set('bucket', bucket)
  if (position) p.set('position', position)
  if (team) p.set('team', team)
  p.set('limit', limit)
  return req(`/preview/players?${p}`)
}

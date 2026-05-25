import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { fetchRookies } from '../api'
import StatusBanner from '../components/StatusBanner'
import TeamBadge from '../components/TeamBadge'
import { useFetch } from '../hooks/useFetch'

const POSITIONS = ['', 'QB', 'RB', 'WR', 'TE', 'OL', 'OT', 'DL', 'EDGE', 'LB', 'DB', 'CB', 'S', 'K', 'P']
const FALLBACK_HISTORICAL_YEARS = Array.from({ length: 25 }, (_, i) => String(2024 - i))

export default function Rookies() {
  const navigate = useNavigate()
  const [position, setPosition] = useState('')
  const [draftYear, setDraftYear] = useState('all')

  const { data, loading, error } = useFetch(
    () => fetchRookies({
      position: position || undefined,
      draftYear: /^\d+$/.test(draftYear) ? draftYear : undefined,
      mode: draftYear === 'all' ? 'historical' : undefined,
    }),
    [position, draftYear]
  )

  const players = data?.players || []
  const historicalYears = (data?.available_draft_years?.length ? data.available_draft_years : FALLBACK_HISTORICAL_YEARS).map(String)
  const draftClassYears = ['2026', '2025', ...historicalYears.filter(year => year !== '2025' && year !== '2026')]
  const isProspectBoard = data?.source === 'draft_class_2026'
  const isCurrentRookieContext = data?.source === 'players_preview_2026'
  const projectionValue = (p) => p.projected_internal_grade_v1 ?? p.projected_yr1_3_grade

  return (
    <div className="page-container">
      <div className="page-header">
        <h1>Draft Class</h1>
        <p className="sub">
          {draftYear === 'all'
            ? 'All modeled historical draft classes use the local rookie model, including projected year 1-3 grade where available.'
            : data?.source === 'draft_class_2026'
            ? '2026 draft prospects from local preview files. Team and pick fields are candidate context until the real draft/rosters are final.'
            : data?.source === 'players_preview_2026'
              ? '2025 draft class shown in 2026 season roster context. Some players are preview-only until official roster data catches up.'
              : 'Historical draft classes use the local rookie model, including projected year 1-3 grade where modeled.'}
        </p>
      </div>

      <div className="filter-bar">
        <div className="filter-group">
          <label>Draft Class</label>
          <select value={draftYear} onChange={e => setDraftYear(e.target.value)}>
            <option value="all">All Historical Draft Classes</option>
            {draftClassYears.map(year => (
              <option key={year} value={year}>{year} Draft Class</option>
            ))}
          </select>
        </div>
        <div className="filter-group">
          <label>Position</label>
          <select value={position} onChange={e => setPosition(e.target.value)}>
            <option value="">All</option>
            {POSITIONS.filter(Boolean).map(p => <option key={p} value={p}>{p}</option>)}
          </select>
        </div>
      </div>

      {data?.warning && <div className="status info">{data.warning}</div>}

      {(loading || error || players.length === 0) ? (
        <StatusBanner loading={loading} error={error} empty={!loading && !error && players.length === 0} />
      ) : (
        <div className="card" style={{ padding: 0 }}>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>#</th>
                  <th>Player</th>
                  <th>{isProspectBoard ? 'Candidate Team' : 'Team'}</th>
                  <th>Pos</th>
                  <th>Draft</th>
                  <th>College</th>
                  {!isProspectBoard && <th>Pre-Draft</th>}
                  <th>Projection</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {players.map((p, i) => (
                  <tr key={`${p.player_name}-${i}`}>
                    <td><span className="rank-num">{i + 1}</span></td>
                    <td>
                      <span className="player-link" onClick={() => navigate(`/player/${encodeURIComponent(p.player_key || p.player_name)}`)}>
                        {p.player_name}
                      </span>
                    </td>
                    <td><TeamBadge team={p.team} /></td>
                    <td><span className="pos-chip" style={{ fontSize: '0.72rem' }}>{p.position}</span></td>
                    <td><span className="mono">{p.draft_year || '-'} / R{p.draft_round || '-'} / P{p.draft_pick || '-'}</span></td>
                    <td className="wrap">{p.college || '-'}</td>
                    {!isProspectBoard && <td><span className="value-sm">{p.pre_draft_grade?.toFixed?.(1) ?? 'not modeled'}</span></td>}
                    <td>
                      <span className="value-sm">{projectionValue(p)?.toFixed?.(1) ?? 'not modeled'}</span>
                      {p.projection_basis_v1 && (
                        <div className="muted-xs">{p.projection_basis_v1.replaceAll('_', ' ')}</div>
                      )}
                    </td>
                    <td>
                      <span className={`grade-bucket bucket-${p.needs_validation ? 'depth' : 'strong'}`}>
                        {isProspectBoard ? (p.projection_confidence_v1 || 'prospect') : isCurrentRookieContext ? (p.preview_confidence || '-') : (p.recruiting_stars || '-')}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}

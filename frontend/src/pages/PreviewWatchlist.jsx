import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { fetchPreviewPlayers } from '../api'
import StatusBanner from '../components/StatusBanner'
import TeamBadge from '../components/TeamBadge'
import { useFetch } from '../hooks/useFetch'

const BUCKETS = [
  ['watchlist', 'Watchlist'],
  ['needs_validation', 'Needs Validation'],
  ['preview_only', 'Preview Only'],
  ['no_team', 'No Team'],
  ['free_agent', 'Free Agents'],
  ['unassigned', 'Unassigned Rookies'],
  ['retired', 'Retired Before Roster'],
  ['all', 'All Preview Rows'],
]

const POSITIONS = ['', 'QB', 'RB', 'WR', 'TE', 'OL', 'OT', 'IOL', 'DL', 'EDGE', 'LB', 'CB', 'S', 'DB', 'K', 'P']

function clean(value) {
  return value ? String(value).replaceAll('_', ' ') : '-'
}

export default function PreviewWatchlist() {
  const navigate = useNavigate()
  const [bucket, setBucket] = useState('watchlist')
  const [position, setPosition] = useState('')
  const [team, setTeam] = useState('')

  const { data, loading, error } = useFetch(
    () => fetchPreviewPlayers({ bucket, position: position || undefined, team: team.trim() || undefined }),
    [bucket, position, team]
  )

  const players = data?.players || []
  const summary = data?.summary || {}

  return (
    <div className="page-container">
      <div className="page-header">
        <h1>Preview Watchlist</h1>
        <p className="sub">
          2026 current-context audit view for preview-only players, no-team rows, free agents, unassigned rookies, and records that still need validation.
        </p>
      </div>

      <div className="filter-bar">
        <div className="filter-group">
          <label>View</label>
          <select value={bucket} onChange={e => setBucket(e.target.value)}>
            {BUCKETS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        </div>
        <div className="filter-group">
          <label>Position</label>
          <select value={position} onChange={e => setPosition(e.target.value)}>
            <option value="">All</option>
            {POSITIONS.filter(Boolean).map(pos => <option key={pos} value={pos}>{pos}</option>)}
          </select>
        </div>
        <div className="filter-group">
          <label>Team</label>
          <input value={team} onChange={e => setTeam(e.target.value.toUpperCase())} placeholder="NE" maxLength={3} />
        </div>
      </div>

      <div className="stat-grid" style={{ marginBottom: 16 }}>
        <div className="card-field"><span className="label">Preview Rows</span><span className="value-lg">{summary.rows ?? '-'}</span></div>
        <div className="card-field"><span className="label">Needs Validation</span><span className="value-lg">{summary.needs_validation ?? '-'}</span></div>
        <div className="card-field"><span className="label">Preview Only</span><span className="value-lg">{summary.preview_only ?? '-'}</span></div>
        <div className="card-field"><span className="label">No Team</span><span className="value-lg">{summary.missing_team ?? '-'}</span></div>
        <div className="card-field"><span className="label">Free Agents</span><span className="value-lg">{summary.free_agent ?? '-'}</span></div>
        <div className="card-field"><span className="label">Unassigned</span><span className="value-lg">{summary.unassigned ?? '-'}</span></div>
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
                  <th>Player</th>
                  <th>Team</th>
                  <th>Pos</th>
                  <th>Preview Status</th>
                  <th>Roster Status</th>
                  <th>Confidence</th>
                  <th>Draft</th>
                  <th>College</th>
                  <th>Source Note</th>
                </tr>
              </thead>
              <tbody>
                {players.map((p, i) => (
                  <tr key={`${p.player_key || p.player_name}-${i}`}>
                    <td>
                      <span className="player-link" onClick={() => navigate(`/player/${encodeURIComponent(p.player_key || p.player_name)}`)}>
                        {p.player_name}
                      </span>
                    </td>
                    <td><TeamBadge team={p.preview_team} /></td>
                    <td><span className="pos-chip" style={{ fontSize: '0.72rem' }}>{p.position || '-'}</span></td>
                    <td>{clean(p.preview_status)}</td>
                    <td>{clean(p.preview_roster_status)}</td>
                    <td>
                      <span className={`grade-bucket bucket-${p.needs_validation ? 'depth' : 'strong'}`}>
                        {p.needs_validation ? 'needs check' : (p.preview_confidence || '-')}
                      </span>
                    </td>
                    <td>{p.draft_year ? `${p.draft_year} R${p.draft_round || '-'} P${p.draft_pick || '-'}` : '-'}</td>
                    <td className="wrap">{p.college || '-'}</td>
                    <td className="wrap">{p.identity_override_reason_2026 || p.preview_sources || '-'}</td>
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

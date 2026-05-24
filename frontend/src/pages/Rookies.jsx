import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { fetchRookies } from '../api'
import StatusBanner from '../components/StatusBanner'
import TeamBadge from '../components/TeamBadge'
import { useFetch } from '../hooks/useFetch'

const POSITIONS = ['', 'QB', 'RB', 'WR', 'TE', 'OL', 'OT', 'DL', 'EDGE', 'LB', 'DB', 'CB', 'S', 'K', 'P']

export default function Rookies() {
  const navigate = useNavigate()
  const [position, setPosition] = useState('')
  const [draftYear, setDraftYear] = useState('2026')

  const { data, loading, error } = useFetch(
    () => fetchRookies({
      position: position || undefined,
      draftYear: draftYear || undefined,
    }),
    [position, draftYear]
  )

  const players = data?.players || []

  return (
    <div className="page-container">
      <div className="page-header">
        <h1>Draft Class</h1>
        <p className="sub">
          {data?.source === 'draft_class_2026'
            ? '2026 draft class/prospect board from local preview files. Pick/team order is candidate context, not final roster truth.'
            : data?.source === 'players_preview_2026'
              ? '2025 rookie class in 2026 season context. Model scores are not available for the full class yet.'
            : 'Projected year 1-3 grade from the rookie model'}
        </p>
      </div>

      <div className="filter-bar">
        <div className="filter-group">
          <label>Position</label>
          <select value={position} onChange={e => setPosition(e.target.value)}>
            <option value="">All</option>
            {POSITIONS.filter(Boolean).map(p => <option key={p} value={p}>{p}</option>)}
          </select>
        </div>
        <div className="filter-group">
          <label>Draft Year</label>
          <input
            type="number"
            min="2000"
            max="2030"
            value={draftYear}
            onChange={e => setDraftYear(e.target.value)}
            style={{ width: 100 }}
          />
        </div>
      </div>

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
                  <th>Team</th>
                  <th>Pos</th>
                  <th>Draft</th>
                  <th>College</th>
                  <th>Pre-Draft</th>
                  <th>Projection</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {players.map((p, i) => (
                  <tr key={`${p.player_name}-${i}`}>
                    <td><span className="rank-num">{i + 1}</span></td>
                    <td>
                      <span className="player-link" onClick={() => p.player_key?.startsWith?.('draft:')
                        ? null
                        : navigate(`/player/${encodeURIComponent(p.player_key || p.player_name)}`)}
                      >
                        {p.player_name}
                      </span>
                    </td>
                    <td><TeamBadge team={p.team} /></td>
                    <td><span className="pos-chip" style={{ fontSize: '0.72rem' }}>{p.position}</span></td>
                    <td><span className="mono">{p.draft_year || '-'} / R{p.draft_round || '-'} / P{p.draft_pick || '-'}</span></td>
                    <td className="wrap">{p.college || '-'}</td>
                    <td><span className="value-sm">{p.pre_draft_grade?.toFixed?.(1) ?? '-'}</span></td>
                    <td><span className="value-sm">{p.projected_yr1_3_grade?.toFixed?.(1) ?? '-'}</span></td>
                    <td>
                      <span className={`grade-bucket bucket-${p.needs_validation ? 'depth' : 'strong'}`}>
                        {p.preview_confidence || p.recruiting_stars || '-'}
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

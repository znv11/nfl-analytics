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
      draftYear,
    }),
    [position, draftYear]
  )

  const players = data?.players || []
  const is2026 = draftYear === '2026'

  return (
    <div className="page-container">
      <div className="page-header">
        <h1>Draft Class</h1>
        <p className="sub">
          {is2026
            ? 'All 257 picks from the 2026 draft, plus combine participants who were not drafted.'
            : 'The 2025 draft class with the 2026 team shown in local preview files.'}
        </p>
      </div>

      <div className="filter-bar">
        <div className="filter-group">
          <label>Draft Class</label>
          <select value={draftYear} onChange={e => setDraftYear(e.target.value)}>
            <option value="2026">2026 Draft Class</option>
            <option value="2025">2025 Draft Class</option>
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
                  <th>Team</th>
                  <th>Pos</th>
                  <th>Draft</th>
                  <th>College</th>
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
                    <td><span className="mono">{p.draft_pick ? `R${p.draft_round} / P${p.draft_pick}` : '-'}</span></td>
                    <td className="wrap">{p.college || '-'}</td>
                    <td>
                      <span className={`grade-bucket bucket-${p.needs_validation ? 'depth' : 'strong'}`}>
                        {is2026 ? (p.draft_pick ? 'drafted' : 'not drafted') : p.needs_validation ? 'needs check' : (p.preview_confidence || '-')}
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

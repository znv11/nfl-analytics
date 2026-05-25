import { useNavigate } from 'react-router-dom'
import { useState } from 'react'
import { useFetch } from '../hooks/useFetch'
import { fetchTeams } from '../api'
import StatusBanner from '../components/StatusBanner'

export default function Teams() {
  const navigate = useNavigate()
  const [season, setSeason] = useState('2026')
  const { data, loading, error } = useFetch(() => fetchTeams({ season }), [season])
  const teams = data?.teams || []

  const isPreview = Number(data?.season || season) === 2026
  const scoreKey = isPreview && data?.source === 'team_strength_2026_v1' ? 'team_strength_2026_v1' : isPreview ? 'preview_strength_score' : 'total_gap_score'
  const maxAbs = teams.length ? Math.max(...teams.map(t => Math.abs(t[scoreKey] || 0)), 1) : 1

  return (
    <div className="page-container">
      <div className="page-header">
        <h1>League Overview</h1>
        <p className="sub">
          {isPreview
            ? '2026 season strength blends preview rosters, internal player grades, rookie context, availability, and validation penalties. It is not a win-total projection yet.'
            : '2024 season ranks teams against the championship-template model. Higher scores mean closer to the template.'}
        </p>
      </div>

      <div className="filter-bar">
        <div className="filter-group">
          <label>Season</label>
          <select value={season} onChange={e => setSeason(e.target.value)}>
            <option value="2026">2026 Season</option>
            <option value="2024">2024 Season</option>
          </select>
        </div>
      </div>

      {(loading || error || teams.length === 0) ? (
        <StatusBanner loading={loading} error={error} empty={!loading && !error && teams.length === 0} />
      ) : (
        <div className="card" style={{ padding: 0 }}>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Rank</th>
                  <th>Team</th>
                  <th>{isPreview && data?.source === 'team_strength_2026_v1' ? 'Strength' : isPreview ? 'Preview Score' : 'Gap Score'}</th>
                  {isPreview && <th>Players</th>}
                  {isPreview && <th>Rookies</th>}
                  {isPreview && <th>Schedule</th>}
                  {isPreview && <th>Market Wins</th>}
                  {isPreview && <th>Needs Validation</th>}
                  <th style={{ minWidth: 200 }}>{isPreview ? 'Coverage' : 'vs. Championship Template'}</th>
                </tr>
              </thead>
              <tbody>
                {teams.map((t, i) => {
                  const gap = t[scoreKey] || 0
                  const isPos = gap >= 0
                  const barPct = Math.abs(gap) / maxAbs * 100
                  return (
                    <tr key={t.team}>
                      <td><span className="rank-num">#{t.rank}</span></td>
                      <td>
                        <span className="player-link" onClick={() => navigate(`/team/${t.team}?season=${season}`)}>
                          {t.team}
                        </span>
                      </td>
                      <td>
                        <span className={`gap-val ${isPos ? 'pos' : 'neg'}`}>
                          {isPos ? '+' : ''}{Number(gap).toFixed(1)}
                        </span>
                      </td>
                      {isPreview && <td>{t.players}</td>}
                      {isPreview && <td>{t.rookies}</td>}
                      {isPreview && <td>{t.schedule_context_2026_v1 != null ? Number(t.schedule_context_2026_v1).toFixed(1) : '-'}</td>}
                      {isPreview && <td>{t.projected_market_wins_2026 != null ? Number(t.projected_market_wins_2026).toFixed(1) : '-'}</td>}
                      {isPreview && <td>{t.needs_validation}</td>}
                      <td>
                        <div className="team-rank-bar-wrap">
                          <div className="team-rank-bar-track">
                            <div className={`team-rank-bar-fill ${isPos ? 'pos' : 'neg'}`} style={{ width: `${barPct}%` }} />
                          </div>
                        </div>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}

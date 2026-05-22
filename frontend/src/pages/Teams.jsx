import { useNavigate } from 'react-router-dom'
import { useFetch } from '../hooks/useFetch'
import { fetchTeams } from '../api'
import StatusBanner from '../components/StatusBanner'

export default function Teams() {
  const navigate = useNavigate()
  const { data, loading, error } = useFetch(fetchTeams, [])
  const teams = data?.teams || []

  const maxAbs = teams.length ? Math.max(...teams.map(t => Math.abs(t.total_gap_score)), 1) : 1

  return (
    <div className="page-container">
      <div className="page-header">
        <h1>League Overview</h1>
        <p className="sub">Teams ranked by proximity to championship template — higher is closer (2024)</p>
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
                  <th>Gap Score</th>
                  <th style={{ minWidth: 200 }}>vs. Championship Template</th>
                </tr>
              </thead>
              <tbody>
                {teams.map((t, i) => {
                  const gap = t.total_gap_score
                  const isPos = gap >= 0
                  const barPct = Math.abs(gap) / maxAbs * 100
                  return (
                    <tr key={t.team}>
                      <td><span className="rank-num">#{t.rank}</span></td>
                      <td>
                        <span className="player-link" onClick={() => navigate(`/team/${t.team}`)}>
                          {t.team}
                        </span>
                      </td>
                      <td>
                        <span className={`gap-val ${isPos ? 'pos' : 'neg'}`}>
                          {isPos ? '+' : ''}{gap.toFixed(1)}
                        </span>
                      </td>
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

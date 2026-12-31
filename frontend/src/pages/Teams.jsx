import { useNavigate } from 'react-router-dom'
import { fetchTeams } from '../api'
import StatusBanner from '../components/StatusBanner'
import { useFetch } from '../hooks/useFetch'
import { fmtNum } from '../utils'

export default function Teams() {
  const navigate = useNavigate()
  const { data, loading, error } = useFetch(() => fetchTeams(), [])
  const teams = data?.teams || []

  return (
    <div className="page-container">
      <div className="page-header">
        <h1>2026 Teams</h1>
        <p className="sub">
          Roster coverage and schedule context for each team, listed alphabetically. This is not a team-quality ranking.
        </p>
      </div>

      {(loading || error || teams.length === 0) ? (
        <StatusBanner loading={loading} error={error} empty={!loading && !error && teams.length === 0} />
      ) : (
        <div className="card" style={{ padding: 0 }}>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Team</th>
                  <th>Players</th>
                  <th>2025 Draftees</th>
                  <th>Needs Validation</th>
                  <th>Market Wins</th>
                  <th>Schedule Score</th>
                  <th>Net Rest Days</th>
                  <th>Short Rest Games</th>
                  <th>Road Miles (approx)</th>
                </tr>
              </thead>
              <tbody>
                {teams.map(t => (
                  <tr key={t.team}>
                    <td>
                      <span className="player-link" onClick={() => navigate(`/team/${t.team}`)}>{t.team}</span>
                    </td>
                    <td>{t.players}</td>
                    <td>{t.rookies}</td>
                    <td>{t.needs_validation}</td>
                    <td>{fmtNum(t.projected_market_wins_2026)}</td>
                    <td>{fmtNum(t.schedule_context_2026_v1)}</td>
                    <td>{t.net_rest_days_2026 ?? '—'}</td>
                    <td>{t.short_rest_games_2026 ?? '—'}</td>
                    <td>{t.road_travel_miles_approx_2026 != null ? Math.round(t.road_travel_miles_approx_2026).toLocaleString() : '—'}</td>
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

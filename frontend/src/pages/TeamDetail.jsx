import { useNavigate, useParams } from 'react-router-dom'
import { useFetch } from '../hooks/useFetch'
import { fetchTeam } from '../api'
import StatusBanner from '../components/StatusBanner'

function PreviewTable({ title, rows, navigate }) {
  if (!rows?.length) return null
  const playerTarget = (p) => p.player_key || p.matched_player_key || p.player_name
  const rosterStatus = (status) => status ? status.replaceAll('_', ' ') : '-'

  return (
    <div className="card">
      <div className="card-header">
        <span className="card-title">{title}</span>
        <span className="text-muted">{rows.length} shown</span>
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Player</th>
              <th>Pos</th>
              <th>Status</th>
              <th>Roster</th>
              <th>Confidence</th>
              <th>Draft</th>
              <th>College</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((p, i) => (
              <tr key={`${p.player_key || p.player_name}-${i}`}>
                <td>
                  <span
                    className="player-link"
                    onClick={() => navigate(`/player/${encodeURIComponent(playerTarget(p))}`)}
                  >
                    {p.player_name}
                  </span>
                </td>
                <td>{p.position || '-'}</td>
                <td>{p.preview_status || '-'}</td>
                <td>{rosterStatus(p.preview_roster_status)}</td>
                <td>{p.preview_confidence || '-'}</td>
                <td>{p.draft_year ? `${p.draft_year} R${p.draft_round || '-'} P${p.draft_pick || '-'}` : '-'}</td>
                <td>{p.college || '-'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export default function TeamDetail() {
  const { abbr } = useParams()
  const navigate = useNavigate()
  const { data, loading, error } = useFetch(() => fetchTeam(abbr), [abbr])

  if (loading || error || !data) {
    return (
      <div className="page-container">
        <StatusBanner loading={loading} error={error} empty={!data && !loading && !error} />
      </div>
    )
  }

  const {
    team, season, preview_coverage_score, counts = {}, schedule_context = {},
    roster_preview = [], rookies = [], needs_validation = [], warning,
  } = data
  return (
    <div className="page-container">
      <div className="player-hero" style={{ marginBottom: 16 }}>
        <div>
          <div className="player-hero-name">{team}</div>
          <div className="player-hero-meta">
            <span className="side-chip">{season} Preview</span>
            <span>{warning}</span>
          </div>
        </div>
        <div className="player-hero-right">
          <span style={{ fontSize: '0.7rem', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>Coverage Score</span>
          <div className="rank-banner">
            <span className="rank-num-lg">{Number(preview_coverage_score || 0).toFixed(1)}</span>
          </div>
        </div>
      </div>

      {Object.keys(schedule_context).length > 0 && (
        <div className="card">
          <div className="card-header">
            <span className="card-title">2026 Schedule Context</span>
            <span className="text-muted">rank #{schedule_context.schedule_context_rank_2026 || '-'}</span>
          </div>
          <div className="card-grid card-grid-3">
            <div className="card-field"><span className="label">Context</span><span className="value-lg">{schedule_context.schedule_context_2026_v1 ?? '-'}</span></div>
            <div className="card-field"><span className="label">Market Wins</span><span className="value-lg">{schedule_context.projected_market_wins_2026 ?? '-'}</span></div>
            <div className="card-field"><span className="label">Odds Coverage</span><span className="value-lg">{schedule_context.moneyline_games_2026 != null ? `${schedule_context.moneyline_games_2026}/17` : '-'}</span></div>
            <div className="card-field"><span className="label">Net Rest</span><span className="value-lg">{schedule_context.net_rest_days_2026 ?? '-'}</span></div>
            <div className="card-field"><span className="label">Short Rest</span><span className="value-lg">{schedule_context.short_rest_games_2026 ?? '-'}</span></div>
            <div className="card-field"><span className="label">Rest Disadvantage</span><span className="value-lg">{schedule_context.rest_disadvantage_games_2026 ?? '-'}</span></div>
            <div className="card-field"><span className="label">Approx Road Miles</span><span className="value-lg">{schedule_context.road_travel_miles_approx_2026 != null ? Math.round(schedule_context.road_travel_miles_approx_2026).toLocaleString() : '-'}</span></div>
          </div>
        </div>
      )}

      <div className="card">
        <div className="card-header">
          <span className="card-title">2026 Roster Coverage</span>
        </div>
        <div className="card-grid card-grid-3">
          <div className="card-field"><span className="label">Players</span><span className="value-lg">{counts.players ?? 0}</span></div>
          <div className="card-field"><span className="label">2025 Draftees</span><span className="value-lg">{counts.rookies ?? 0}</span></div>
          <div className="card-field"><span className="label">Needs Validation</span><span className="value-lg">{counts.needs_validation ?? 0}</span></div>
        </div>
      </div>

      {rookies.length > 0 && (
        <PreviewTable
          title="2025 Draft Class"
          rows={rookies}
          navigate={navigate}
        />
      )}

      <PreviewTable
        title="Preview Roster"
        rows={roster_preview}
        navigate={navigate}
      />

      {needs_validation.length > 0 && (
        <PreviewTable
          title="Rows That Need Validation"
          rows={needs_validation}
          navigate={navigate}
        />
      )}
    </div>
  )
}

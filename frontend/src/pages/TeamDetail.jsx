import { useParams, useNavigate, useSearchParams } from 'react-router-dom'
import { useFetch } from '../hooks/useFetch'
import { fetchTeam } from '../api'
import StatusBanner from '../components/StatusBanner'
import SurplusChip from '../components/SurplusChip'
import ConfidenceBadge from '../components/ConfidenceBadge'
import GradeBar from '../components/GradeBar'

const UNIT_LABELS = {
  pff_off:        'Offense (Overall)',
  pff_pass:       'Passing Game',
  pff_run:        'Run Game',
  pff_def:        'Defense (Overall)',
  pff_pass_rush:  'Pass Rush',
  pff_coverage:   'Coverage',
  pff_run_def:    'Run Defense',
  pff_st:         'Special Teams',
}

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
  const [searchParams] = useSearchParams()
  const selectedSeason = searchParams.get('season') || '2026'
  const { data, loading, error } = useFetch(() => fetchTeam(abbr, { season: selectedSeason }), [abbr, selectedSeason])

  if (loading || error || !data) {
    return (
      <div className="page-container">
        <StatusBanner loading={loading} error={error} empty={!data && !loading && !error} />
      </div>
    )
  }

  if (data.source === 'players_preview_2026') {
    const { team, season, preview_strength_score, counts = {}, roster_preview = [], rookies = [], needs_validation = [], warning } = data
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
              <span className="rank-num-lg">{Number(preview_strength_score || 0).toFixed(1)}</span>
            </div>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <span className="card-title">2026 Roster Coverage</span>
          </div>
          <div className="card-grid card-grid-3">
            <div className="card-field"><span className="label">Players</span><span className="value-lg">{counts.players ?? 0}</span></div>
            <div className="card-field"><span className="label">Rookies</span><span className="value-lg">{counts.rookies ?? 0}</span></div>
            <div className="card-field"><span className="label">Needs Validation</span><span className="value-lg">{counts.needs_validation ?? 0}</span></div>
          </div>
        </div>

        {rookies.length > 0 && (
          <PreviewTable
            title="2026 Rookie / Draft Additions"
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

  if (data.source === 'team_strength_2026_v1') {
    const {
      team,
      season,
      team_strength_2026_v1,
      preview_strength_score,
      league_rank,
      league_total,
      counts = {},
      model_components = {},
      roster_preview = [],
      rookies = [],
      needs_validation = [],
      schedule_context = {},
      warning,
    } = data
    return (
      <div className="page-container">
        <div className="player-hero" style={{ marginBottom: 16 }}>
          <div>
            <div className="player-hero-name">{team}</div>
            <div className="player-hero-meta">
              <span className="side-chip">{season} Strength v1</span>
              <span>{warning}</span>
            </div>
          </div>
          <div className="player-hero-right">
            <span style={{ fontSize: '0.7rem', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>League Rank</span>
            <div className="rank-banner">
              <span className="rank-num-lg">#{league_rank}</span>
              <span className="rank-of">of {league_total}</span>
            </div>
            <span className="gap-val pos" style={{ fontSize: '1.1rem' }}>{Number(team_strength_2026_v1 || 0).toFixed(1)} strength</span>
          </div>
        </div>

        <div className="card">
          <div className="card-header">
            <span className="card-title">Model Components</span>
            <span className="text-muted">preview coverage {Number(preview_strength_score || 0).toFixed(1)}</span>
          </div>
          <div className="card-grid card-grid-3">
            <div className="card-field"><span className="label">QB</span><span className="value-lg">{model_components.qb_score ?? '-'}</span></div>
            <div className="card-field"><span className="label">Skill</span><span className="value-lg">{model_components.skill_score ?? '-'}</span></div>
            <div className="card-field"><span className="label">OL</span><span className="value-lg">{model_components.ol_score ?? '-'}</span></div>
            <div className="card-field"><span className="label">DL</span><span className="value-lg">{model_components.dl_score ?? '-'}</span></div>
            <div className="card-field"><span className="label">LB</span><span className="value-lg">{model_components.lb_score ?? '-'}</span></div>
            <div className="card-field"><span className="label">DB</span><span className="value-lg">{model_components.db_score ?? '-'}</span></div>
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
            <div className="card-field"><span className="label">Rookies</span><span className="value-lg">{counts.rookies ?? 0}</span></div>
            <div className="card-field"><span className="label">Needs Validation</span><span className="value-lg">{counts.needs_validation ?? 0}</span></div>
          </div>
        </div>

        {rookies.length > 0 && <PreviewTable title="2026 Rookie / Draft Additions" rows={rookies} navigate={navigate} />}
        <PreviewTable title="Preview Roster" rows={roster_preview} navigate={navigate} />
        {needs_validation.length > 0 && <PreviewTable title="Rows That Need Validation" rows={needs_validation} navigate={navigate} />}
      </div>
    )
  }

  const { team, season, total_gap_score, league_rank, league_total, unit_gaps, top_surplus_players } = data
  const isPos = total_gap_score >= 0
  const offPlayers = top_surplus_players?.offense || []
  const defPlayers = top_surplus_players?.defense || []

  return (
    <div className="page-container">
      {/* Header */}
      <div className="player-hero" style={{ marginBottom: 16 }}>
        <div>
          <div className="player-hero-name">{team}</div>
          <div className="player-hero-meta">
            <span className="side-chip">{season} Season</span>
          </div>
        </div>
        <div className="player-hero-right">
          <span style={{ fontSize: '0.7rem', color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>League Rank</span>
          <div className="rank-banner">
            <span className="rank-num-lg">#{league_rank}</span>
            <span className="rank-of">of {league_total}</span>
          </div>
          <span className={`gap-val ${isPos ? 'pos' : 'neg'}`} style={{ fontSize: '1.1rem' }}>
            {isPos ? '+' : ''}{total_gap_score.toFixed(1)} gap score
          </span>
        </div>
      </div>

      {/* Unit Gaps */}
      {unit_gaps && Object.keys(unit_gaps).length > 0 && (
        <div className="card">
          <div className="card-header">
            <span className="card-title">Unit Performance vs. Championship Template</span>
          </div>
          <div className="unit-rows">
            {Object.entries(unit_gaps).map(([key, u]) => {
              const gap = u.gap
              const isUnitPos = gap >= 0
              return (
                <div key={key} className="unit-row">
                  <span className="unit-row-name">{UNIT_LABELS[key] || key}</span>
                  <span className="unit-row-grade" style={{ color: 'var(--text-primary)' }}>
                    {u.grade != null ? u.grade.toFixed(1) : '—'}
                  </span>
                  <div className="unit-row-track">
                    <div className="unit-row-fill" style={{ width: `${Math.min((u.grade || 0), 100)}%` }} />
                  </div>
                  <span className="label" style={{ width: 50, textAlign: 'right', flexShrink: 0 }}>
                    SB {u.championship_avg != null ? u.championship_avg.toFixed(1) : '—'}
                  </span>
                  <span className={`unit-row-gap ${isUnitPos ? 'pos' : 'neg'}`}>
                    {isUnitPos ? '+' : ''}{gap != null ? gap.toFixed(1) : '—'}
                  </span>
                </div>
              )
            })}
          </div>
        </div>
      )}

      {/* Top Surplus Players */}
      {(offPlayers.length > 0 || defPlayers.length > 0) && (
        <div className="card">
          <div className="card-header">
            <span className="card-title">Top Value Players on Roster</span>
          </div>
          <div className="surplus-section">
            <div>
              <div className="surplus-col-title">Offense</div>
              {offPlayers.length === 0
                ? <span className="text-muted">No data</span>
                : offPlayers.map((p, i) => (
                  <div key={i} className="surplus-player-row">
                    <span className="surplus-player-pos">{p.position}</span>
                    <span
                      className="surplus-player-name player-link"
                      onClick={() => navigate(`/player/${encodeURIComponent(p.player_key || p.player_name)}`)}
                    >
                      {p.player_name}
                    </span>
                    <GradeBar grade={p.pff_grade} inline />
                    <SurplusChip value={p.surplus_m} />
                  </div>
                ))}
            </div>
            <div>
              <div className="surplus-col-title">Defense</div>
              {defPlayers.length === 0
                ? <span className="text-muted">No data</span>
                : defPlayers.map((p, i) => (
                  <div key={i} className="surplus-player-row">
                    <span className="surplus-player-pos">{p.position}</span>
                    <span
                      className="surplus-player-name player-link"
                      onClick={() => navigate(`/player/${encodeURIComponent(p.player_key || p.player_name)}`)}
                    >
                      {p.player_name}
                    </span>
                    <GradeBar grade={p.pff_grade} inline />
                    <SurplusChip value={p.surplus_m} />
                  </div>
                ))}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

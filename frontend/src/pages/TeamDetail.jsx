import { useParams, useNavigate } from 'react-router-dom'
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
                      onClick={() => navigate(`/player/${encodeURIComponent(p.player_name)}`)}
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
                      onClick={() => navigate(`/player/${encodeURIComponent(p.player_name)}`)}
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

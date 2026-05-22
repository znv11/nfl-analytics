import GradeBar from '../GradeBar'
import { fmtNum, fmtPct } from '../../utils'

export default function PassRushTable({ data }) {
  if (!data) return null
  const {
    pass_rush_win_rate, true_pass_set_win_rate, prp,
    grades_pass_rush_defense, total_pressures, sacks, hurries, hits,
    snap_counts_pass_rush,
  } = data

  return (
    <div>
      <div className="card-grid card-grid-2" style={{ marginBottom: 16 }}>
        <div className="card-field">
          <span className="label">Pass Rush Win Rate</span>
          <span className="value-lg">{fmtPct(pass_rush_win_rate)}</span>
          {true_pass_set_win_rate != null && (
            <span className="text-muted" style={{ fontSize: '0.78rem' }}>
              True pass set: {fmtPct(true_pass_set_win_rate)}
            </span>
          )}
        </div>
        <div className="card-field">
          <span className="label">PRP</span>
          <span className="value-lg">{fmtNum(prp, 1)}</span>
          <span className="text-muted" style={{ fontSize: '0.78rem' }}>Pass Rush Productivity</span>
        </div>
      </div>

      {grades_pass_rush_defense != null && (
        <div style={{ marginBottom: 16 }}>
          <GradeBar grade={grades_pass_rush_defense} label="PFF Pass Rush Grade" />
        </div>
      )}

      <div className="stat-strip">
        <div className="stat">
          <span className="label">Total Pressures</span>
          <span className="value-sm">{fmtNum(total_pressures, 0)}</span>
        </div>
        <div className="stat">
          <span className="label">Sacks</span>
          <span className="value-sm">{fmtNum(sacks, 0)}</span>
        </div>
        <div className="stat">
          <span className="label">Hurries</span>
          <span className="value-sm">{fmtNum(hurries, 0)}</span>
        </div>
        <div className="stat">
          <span className="label">Hits</span>
          <span className="value-sm">{fmtNum(hits, 0)}</span>
        </div>
        {snap_counts_pass_rush != null && (
          <div className="stat">
            <span className="label">Pass Rush Snaps</span>
            <span className="value-sm">{fmtNum(snap_counts_pass_rush, 0)}</span>
          </div>
        )}
      </div>
    </div>
  )
}

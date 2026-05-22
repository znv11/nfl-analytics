import GradeBar from '../GradeBar'
import { fmtNum } from '../../utils'

export default function PerformanceCard({ perf }) {
  if (!perf || perf.pff_grade == null) return null

  const { pff_grade, projected_grade, years_from_peak, is_decline_phase, expected_delta_next_yr, age } = perf

  const deltaSign = expected_delta_next_yr != null ? (expected_delta_next_yr >= 0 ? '+' : '') : null
  const deltaColor = expected_delta_next_yr != null
    ? (expected_delta_next_yr >= 0 ? 'var(--grade-elite)' : 'var(--grade-low)')
    : 'var(--text-muted)'

  return (
    <div className="card">
      <div className="card-header">
        <span className="card-title">Performance 2024</span>
        {is_decline_phase && (
          <span style={{ fontSize: '0.75rem', color: 'var(--grade-mid)', background: 'rgba(245,158,11,0.1)', padding: '2px 8px', borderRadius: 4 }}>
            Decline Phase
          </span>
        )}
      </div>

      <div className="card-grid card-grid-2">
        <GradeBar grade={pff_grade} label="PFF Grade (2024)" />
        {projected_grade != null && (
          <GradeBar grade={projected_grade} label="Projected Grade (2025)" />
        )}
      </div>

      <div className="stat-strip">
        {age != null && (
          <div className="stat">
            <span className="label">Age</span>
            <span className="value-sm">{Math.round(age)}</span>
          </div>
        )}
        {years_from_peak != null && (
          <div className="stat">
            <span className="label">Peak Window</span>
            <span className="value-sm">
              {years_from_peak > 0
                ? `${fmtNum(years_from_peak, 0)} yr to peak`
                : years_from_peak === 0
                ? 'At peak'
                : `${fmtNum(Math.abs(years_from_peak), 0)} yr past peak`}
            </span>
          </div>
        )}
        {expected_delta_next_yr != null && (
          <div className="stat">
            <span className="label">Expected Δ 2025</span>
            <span className="value-sm" style={{ color: deltaColor }}>
              {deltaSign}{fmtNum(expected_delta_next_yr, 1)} pts
            </span>
          </div>
        )}
      </div>
    </div>
  )
}

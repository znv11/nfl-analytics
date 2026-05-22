import GradeBar from '../GradeBar'
import { fmtNum } from '../../utils'

export default function RookieProjectionCard({ projection }) {
  if (!projection || projection.projected_yr1_3_grade == null) return null
  const { projected_yr1_3_grade, draft_round, draft_pick, position_percentile } = projection

  return (
    <div className="card">
      <div className="card-header">
        <span className="card-title">Rookie Projection</span>
        <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>Model 4</span>
      </div>
      <div style={{ marginBottom: 16 }}>
        <GradeBar grade={projected_yr1_3_grade} label="Projected Grade — Years 1–3" />
      </div>
      <div className="stat-strip">
        {draft_round != null && (
          <div className="stat">
            <span className="label">Draft</span>
            <span className="value-sm">Rd {draft_round}{draft_pick != null ? `, Pick ${draft_pick}` : ''}</span>
          </div>
        )}
        {position_percentile != null && (
          <div className="stat">
            <span className="label">Position Percentile</span>
            <span className="value-sm">Top {Math.round(100 - position_percentile * 100)}%</span>
          </div>
        )}
      </div>
    </div>
  )
}

import GradeBar from '../GradeBar'
import { fmtNum, fmtPct } from '../../utils'

export default function OLBlockingCard({ data }) {
  if (!data || Object.keys(data).length === 0) return null
  const { grades_pass_block, grades_run_block, pbe, pressures_allowed, sacks_allowed, total_snaps } = data

  return (
    <div className="card">
      <div className="card-header">
        <span className="card-title">Blocking Grades (2024)</span>
      </div>
      <div className="card-grid card-grid-2" style={{ marginBottom: 16 }}>
        <GradeBar grade={grades_pass_block} label="Pass Block Grade" />
        <GradeBar grade={grades_run_block} label="Run Block Grade" />
      </div>
      <div className="stat-strip">
        {pbe != null && (
          <div className="stat">
            <span className="label">PBE</span>
            <span className="value-sm">{fmtPct(pbe)}</span>
          </div>
        )}
        {pressures_allowed != null && (
          <div className="stat">
            <span className="label">Pressures Allowed</span>
            <span className="value-sm">{fmtNum(pressures_allowed, 0)}</span>
          </div>
        )}
        {sacks_allowed != null && (
          <div className="stat">
            <span className="label">Sacks Allowed</span>
            <span className="value-sm">{fmtNum(sacks_allowed, 0)}</span>
          </div>
        )}
        {total_snaps != null && (
          <div className="stat">
            <span className="label">Snaps</span>
            <span className="value-sm">{fmtNum(total_snaps, 0)}</span>
          </div>
        )}
      </div>
    </div>
  )
}

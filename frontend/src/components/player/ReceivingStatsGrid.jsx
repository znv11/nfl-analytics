import GradeBar from '../GradeBar'
import { fmtNum, fmtPct } from '../../utils'

function Stat({ label, value, sub }) {
  return (
    <div className="card-field">
      <span className="label">{label}</span>
      <span className="value-md">{value ?? '—'}</span>
      {sub && <span className="text-muted" style={{ fontSize: '0.75rem' }}>{sub}</span>}
    </div>
  )
}

export default function ReceivingStatsGrid({ data }) {
  if (!data) return null
  const {
    yprr, grades_pass_route, yards_after_catch_per_reception,
    avg_depth_of_target, contested_catch_rate, targeted_qb_rating,
    targets, routes, drop_rate,
  } = data

  return (
    <div className="card-grid card-grid-3" style={{ gap: 16 }}>
      <div className="card-field">
        <span className="label">YPRR</span>
        <span className="value-md">{fmtNum(yprr, 2)}</span>
        <span className="text-muted" style={{ fontSize: '0.75rem' }}>{fmtNum(routes, 0)} routes</span>
      </div>
      <div className="card-field" style={{ gridColumn: 'span 2' }}>
        <GradeBar grade={grades_pass_route} label="Route Running Grade" />
      </div>
      <Stat label="YAC / Rec" value={fmtNum(yards_after_catch_per_reception, 1)} />
      <Stat label="Avg Depth of Target" value={fmtNum(avg_depth_of_target, 1) + ' yds'} />
      <Stat label="Contested Catch %" value={fmtPct(contested_catch_rate)} />
      <Stat label="Target QB Rating" value={fmtNum(targeted_qb_rating, 1)} />
      <Stat label="Targets" value={fmtNum(targets, 0)} />
      <Stat label="Drop Rate" value={fmtPct(drop_rate)} />
    </div>
  )
}

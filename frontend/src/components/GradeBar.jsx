import { gradeClass, fmtGrade } from '../utils'

export default function GradeBar({ grade, label, inline = false }) {
  const pct = grade != null ? Math.min(100, Math.max(0, Number(grade))) : 0
  const cls = gradeClass(grade)
  const display = fmtGrade(grade)

  if (inline) {
    return (
      <div className="grade-bar-inline">
        <div className="grade-bar-track">
          <div className={`grade-bar-fill ${cls}`} style={{ width: `${pct}%` }} />
        </div>
        <span className={`grade-bar-num ${cls}`}>{display}</span>
      </div>
    )
  }

  return (
    <div className="grade-bar-wrap">
      {label && <span className="grade-bar-label label">{label}</span>}
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <div className="grade-bar-track" style={{ flex: 1 }}>
          <div className={`grade-bar-fill ${cls}`} style={{ width: `${pct}%` }} />
        </div>
        <span className={`grade-bar-num ${cls}`}>{display}</span>
      </div>
    </div>
  )
}

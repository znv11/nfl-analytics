import { fmtNum, fmtPct } from '../../utils'

function durabilityLabel(missed) {
  if (missed == null) return null
  if (missed < 1) return { text: 'Very Durable', color: 'var(--grade-elite)' }
  if (missed < 3) return { text: 'Typical', color: 'var(--grade-good)' }
  if (missed < 5) return { text: 'Some Concern', color: 'var(--grade-mid)' }
  return { text: 'Injury Risk', color: 'var(--grade-low)' }
}

export default function InjuryCard({ injury }) {
  if (!injury) return null
  const { games_missed_avg, inj_report_rate_prior } = injury
  const dur = durabilityLabel(games_missed_avg)

  return (
    <div className="card">
      <div className="card-header">
        <span className="card-title">Injury Risk</span>
        {dur && <span style={{ fontSize: '0.78rem', color: dur.color }}>{dur.text}</span>}
      </div>
      <div className="card-grid card-grid-2">
        <div className="card-field">
          <span className="label">Games Missed / Season</span>
          <span className="value-lg">{fmtNum(games_missed_avg, 1)}</span>
          <span className="text-muted" style={{ fontSize: '0.78rem' }}>avg over career</span>
        </div>
        <div className="card-field">
          <span className="label">Injury Report Rate</span>
          <span className="value-lg">{fmtPct(inj_report_rate_prior != null ? inj_report_rate_prior * 100 : null)}</span>
          <span className="text-muted" style={{ fontSize: '0.78rem' }}>weeks appearing on report</span>
        </div>
      </div>
    </div>
  )
}

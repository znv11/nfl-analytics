import { fmtPct } from '../../utils'

function moveabilityLabel(pct) {
  if (pct == null) return null
  if (pct < 0.3) return { text: 'Easy Cut / Trade', color: 'var(--grade-elite)' }
  if (pct < 0.6) return { text: 'Moderate', color: 'var(--grade-mid)' }
  return { text: 'Locked In', color: 'var(--grade-low)' }
}

export default function ContractStructureCard({ structure }) {
  if (!structure || structure.guaranteed_pct == null) return null
  const mv = moveabilityLabel(structure.guaranteed_pct)
  const pct = structure.guaranteed_pct * 100

  return (
    <div className="card">
      <div className="card-header">
        <span className="card-title">Contract Structure</span>
        {mv && <span style={{ fontSize: '0.78rem', color: mv.color }}>{mv.text}</span>}
      </div>
      <div className="card-field">
        <span className="label">Guaranteed %</span>
        <span className="value-lg">{fmtPct(pct)}</span>
        <div style={{ marginTop: 8, height: 8, background: 'var(--bg-elevated)', borderRadius: 4, overflow: 'hidden' }}>
          <div style={{ width: `${Math.min(pct, 100)}%`, height: '100%', background: 'var(--accent)', borderRadius: 4 }} />
        </div>
      </div>
    </div>
  )
}

import { parseConfidence, confidenceLabel } from '../utils'

export default function ConfidenceBadge({ tier }) {
  const c = parseConfidence(tier)
  const label = confidenceLabel(tier)
  return (
    <span className={`conf-badge conf-${c}`} title={tier || ''}>
      {label}
    </span>
  )
}

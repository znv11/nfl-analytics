import { surplusClass, fmtM } from '../utils'

export default function SurplusChip({ value, large = false }) {
  const cls = surplusClass(value)
  return (
    <span className={`surplus-chip ${cls}${large ? ' lg' : ''}`}>
      {fmtM(value, { sign: true })}
    </span>
  )
}

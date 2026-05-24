import SurplusChip from '../SurplusChip'
import ConfidenceBadge from '../ConfidenceBadge'
import { fmtM, fmtNum } from '../../utils'

export default function ContractCard({ cv }) {
  if (!cv) return null
  const snapPct = cv.snap_cred != null ? Math.round(cv.snap_cred * 100) : null

  return (
    <div className="card">
      <div className="card-header">
        <span className="card-title">Contract Value Model{cv.model_season ? ` (${cv.model_season})` : ''}</span>
        <ConfidenceBadge tier={cv.confidence_tier} />
      </div>

      <div className="card-grid card-grid-3" style={{ marginBottom: 16 }}>
        <div className="card-field">
          <span className="label">Cap Hit</span>
          <span className="value-lg">{fmtM(cv.cap_hit_m)}</span>
        </div>
        <div className="card-field">
          <span className="label">Market Value</span>
          <span className="value-lg">{fmtM(cv.predicted_cap_m)}</span>
        </div>
        <div className="card-field">
          <span className="label">Surplus</span>
          <SurplusChip value={cv.surplus_m} large />
        </div>
      </div>

      <div className="stat-strip">
        {snapPct != null && (
          <div className="stat">
            <span className="label">Snap Cred</span>
            <span className="value-sm">{snapPct}%</span>
          </div>
        )}
        {cv.total_snaps != null && (
          <div className="stat">
            <span className="label">Snaps</span>
            <span className="value-sm">{cv.total_snaps.toLocaleString()}</span>
          </div>
        )}
        {cv.years_exp != null && (
          <div className="stat">
            <span className="label">Experience</span>
            <span className="value-sm">{Math.round(cv.years_exp)} yr</span>
          </div>
        )}
      </div>
      {cv.note && <div className="preview-sources">{cv.note}</div>}
    </div>
  )
}

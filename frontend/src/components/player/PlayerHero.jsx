import TeamBadge from '../TeamBadge'
import SurplusChip from '../SurplusChip'
import ConfidenceBadge from '../ConfidenceBadge'
import { positionSide } from '../../utils'

export default function PlayerHero({ data }) {
  const cv = data.contract_value || {}
  const previewTeam = data.preview_details?.preview_team
  const showPreviewTeam = previewTeam && previewTeam !== data.team

  return (
    <div className="player-hero">
      <div>
        <div className="player-hero-name">{data.player_name}</div>
        <div className="player-hero-meta">
          <TeamBadge team={data.team} />
          {showPreviewTeam && <span className="preview-chip">2026 team: {previewTeam}</span>}
          <span className="pos-chip">{data.position}</span>
          <span className="side-chip">{positionSide(data.source)}</span>
          {cv.years_exp != null && (
            <span className="text-muted" style={{ fontSize: '0.82rem' }}>
              {Math.round(cv.years_exp)} yr exp
            </span>
          )}
          {data.preview_details && (
            <span className={`preview-chip ${data.preview_details.needs_validation ? 'preview-chip-warn' : ''}`}>
              {data.preview_details.preview_status?.replaceAll('_', ' ') || '2026 preview'}
            </span>
          )}
          {data.prospect_details && (
            <span className="preview-chip preview-chip-warn">2026 draft prospect</span>
          )}
        </div>
      </div>
      <div className="player-hero-right">
        <span className="hero-surplus-label">Contract Value</span>
        <SurplusChip value={cv.surplus_m} large />
        <ConfidenceBadge tier={cv.confidence_tier} />
      </div>
    </div>
  )
}

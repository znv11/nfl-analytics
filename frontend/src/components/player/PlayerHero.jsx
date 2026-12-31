import TeamBadge from '../TeamBadge'
import { sourceLabel } from '../../utils'

export default function PlayerHero({ data }) {
  const previewTeam = data.preview_details?.preview_team
  const showPreviewTeam = previewTeam && previewTeam !== data.team

  return (
    <div className="player-hero">
      <div>
        <div className="player-hero-name">{data.player_name}</div>
        <div className="player-hero-meta">
          <TeamBadge team={data.team} />
          {showPreviewTeam && <span className="preview-chip">2026 team: {previewTeam}</span>}
          {data.position && <span className="pos-chip">{data.position}</span>}
          <span className="side-chip">{sourceLabel(data.source)}</span>
          {data.years_exp != null && (
            <span className="text-muted" style={{ fontSize: '0.82rem' }}>
              {Math.round(data.years_exp)} yr exp
            </span>
          )}
          {data.preview_details && (
            <span className={`preview-chip ${data.preview_details.needs_validation ? 'preview-chip-warn' : ''}`}>
              {data.preview_details.preview_status?.replaceAll('_', ' ') || '2026 preview'}
            </span>
          )}
          {data.prospect_details && (
            <span className="preview-chip">{data.prospect_details.draft_pick ? 'drafted' : 'undrafted combine participant'}</span>
          )}
        </div>
      </div>
    </div>
  )
}

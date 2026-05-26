import { useNavigate } from 'react-router-dom'

export default function TeamBadge({ team, season = 2026 }) {
  const navigate = useNavigate()
  if (!team) return <span className="text-muted">—</span>
  return (
    <span className="team-badge" onClick={() => navigate(`/team/${team}?season=${season}`)}>
      {team}
    </span>
  )
}

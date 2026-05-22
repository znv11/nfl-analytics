import { useNavigate } from 'react-router-dom'

export default function TeamBadge({ team }) {
  const navigate = useNavigate()
  if (!team) return <span className="text-muted">—</span>
  return (
    <span className="team-badge" onClick={() => navigate(`/team/${team}`)}>
      {team}
    </span>
  )
}

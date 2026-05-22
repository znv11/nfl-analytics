import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useFetch } from '../hooks/useFetch'
import { fetchRankings } from '../api'
import StatusBanner from '../components/StatusBanner'
import GradeBar from '../components/GradeBar'
import SurplusChip from '../components/SurplusChip'
import ConfidenceBadge from '../components/ConfidenceBadge'
import TeamBadge from '../components/TeamBadge'
import { fmtM } from '../utils'

const POSITIONS = ['', 'QB', 'WR', 'RB', 'TE', 'DL', 'LB', 'DB', 'T', 'G', 'C']
const SIDES = ['', 'offense', 'defense', 'ol']
const CONF = ['', 'high', 'medium']

export default function Rankings() {
  const navigate = useNavigate()
  const [pos, setPos]  = useState('')
  const [side, setSide] = useState('')
  const [team, setTeam] = useState('')
  const [conf, setConf] = useState('')

  const { data, loading, error } = useFetch(
    () => fetchRankings({ position: pos || undefined, side: side || undefined, team: team.trim() || undefined, minConfidence: conf || undefined }),
    [pos, side, team, conf]
  )

  const players = data?.players || []

  return (
    <div className="page-container">
      <div className="page-header">
        <h1>Value Rankings</h1>
        <p className="sub">Contract surplus — predicted market value minus cap hit (2024)</p>
      </div>

      <div className="filter-bar">
        <div className="filter-group">
          <label>Position</label>
          <select value={pos} onChange={e => setPos(e.target.value)}>
            <option value="">All</option>
            {POSITIONS.filter(Boolean).map(p => <option key={p} value={p}>{p}</option>)}
          </select>
        </div>
        <div className="filter-group">
          <label>Side</label>
          <select value={side} onChange={e => setSide(e.target.value)}>
            <option value="">All</option>
            <option value="offense">Offense</option>
            <option value="defense">Defense</option>
            <option value="ol">O-Line</option>
          </select>
        </div>
        <div className="filter-group">
          <label>Team</label>
          <input
            type="text"
            placeholder="e.g. PHI"
            value={team}
            onChange={e => setTeam(e.target.value)}
            style={{ width: 80 }}
          />
        </div>
        <div className="filter-group">
          <label>Min Confidence</label>
          <select value={conf} onChange={e => setConf(e.target.value)}>
            <option value="">Any</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
          </select>
        </div>
      </div>

      {(loading || error || players.length === 0) ? (
        <StatusBanner loading={loading} error={error} empty={!loading && !error && players.length === 0} />
      ) : (
        <div className="card" style={{ padding: 0 }}>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>#</th>
                  <th>Player</th>
                  <th>Team</th>
                  <th>Pos</th>
                  <th>PFF Grade</th>
                  <th>Cap Hit</th>
                  <th>Surplus</th>
                  <th>Confidence</th>
                </tr>
              </thead>
              <tbody>
                {players.map((p, i) => (
                  <tr key={`${p.player_name}-${i}`}>
                    <td><span className="rank-num">{i + 1}</span></td>
                    <td>
                      <span className="player-link" onClick={() => navigate(`/player/${encodeURIComponent(p.player_name)}`)}>
                        {p.player_name}
                      </span>
                    </td>
                    <td><TeamBadge team={p.team} /></td>
                    <td><span className="pos-chip" style={{ fontSize: '0.72rem' }}>{p.position}</span></td>
                    <td><GradeBar grade={p.pff_grade} inline /></td>
                    <td><span className="mono" style={{ fontSize: '0.88rem', color: 'var(--text-secondary)' }}>{fmtM(p.cap_hit_m)}</span></td>
                    <td><SurplusChip value={p.surplus_m} /></td>
                    <td><ConfidenceBadge tier={p.confidence} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}

import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useFetch } from '../hooks/useFetch'
import { fetchInternalRankings, fetchRankings } from '../api'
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
  const [mode, setMode] = useState('internal')
  const [pos, setPos]  = useState('')
  const [side, setSide] = useState('')
  const [team, setTeam] = useState('')
  const [conf, setConf] = useState('')

  const { data, loading, error } = useFetch(
    () => mode === 'internal'
      ? fetchInternalRankings({ position: pos || undefined, team: team.trim() || undefined })
      : fetchRankings({ position: pos || undefined, side: side || undefined, team: team.trim() || undefined, minConfidence: conf || undefined }),
    [mode, pos, side, team, conf]
  )

  const players = data?.players || []
  const playerTarget = (p) => p.player_key || p.player_name

  return (
    <div className="page-container">
      <div className="page-header">
        <h1>{mode === 'internal' ? 'Internal Rankings' : 'Value Rankings'}</h1>
        <p className="sub">
          {mode === 'internal'
            ? 'Internal Grade v1 combines local performance, position context, and availability into one player score. Confidence reflects data coverage.'
            : 'Contract Value uses the 2024 surplus model: predicted market value minus cap hit, with confidence tied to snaps and data coverage.'}
        </p>
      </div>

      <div className="filter-bar">
        <div className="filter-group">
          <label>Mode</label>
          <select value={mode} onChange={e => setMode(e.target.value)}>
            <option value="internal">Internal Grade</option>
            <option value="surplus">Contract Value</option>
          </select>
        </div>
        <div className="filter-group">
          <label>Position</label>
          <select value={pos} onChange={e => setPos(e.target.value)}>
            <option value="">All</option>
            {POSITIONS.filter(Boolean).map(p => <option key={p} value={p}>{p}</option>)}
          </select>
        </div>
        {mode === 'surplus' && <div className="filter-group">
          <label>Side</label>
          <select value={side} onChange={e => setSide(e.target.value)}>
            <option value="">All</option>
            <option value="offense">Offense</option>
            <option value="defense">Defense</option>
            <option value="ol">O-Line</option>
          </select>
        </div>}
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
        {mode === 'surplus' && <div className="filter-group">
          <label>Min Confidence</label>
          <select value={conf} onChange={e => setConf(e.target.value)}>
            <option value="">Any</option>
            <option value="high">High</option>
            <option value="medium">Medium</option>
          </select>
        </div>}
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
                  <th>{mode === 'internal' ? 'Internal Grade' : 'PFF Grade'}</th>
                  {mode === 'surplus' && <th>Cap Hit</th>}
                  {mode === 'surplus' && <th>Surplus</th>}
                  <th>Confidence</th>
                </tr>
              </thead>
              <tbody>
                {players.map((p, i) => (
                  <tr key={`${p.player_name}-${i}`}>
                    <td><span className="rank-num">{i + 1}</span></td>
                    <td>
                      <span className="player-link" onClick={() => navigate(`/player/${encodeURIComponent(playerTarget(p))}`)}>
                        {p.player_name}
                      </span>
                    </td>
                    <td><TeamBadge team={p.team} season={mode === 'surplus' ? 2024 : 2026} /></td>
                    <td><span className="pos-chip" style={{ fontSize: '0.72rem' }}>{p.position}</span></td>
                    <td><GradeBar grade={mode === 'internal' ? p.internal_grade : p.pff_grade} inline /></td>
                    {mode === 'surplus' && <td><span className="mono" style={{ fontSize: '0.88rem', color: 'var(--text-secondary)' }}>{fmtM(p.cap_hit_m)}</span></td>}
                    {mode === 'surplus' && <td><SurplusChip value={p.surplus_m} /></td>}
                    <td>
                      {mode === 'internal'
                        ? <span className={`grade-bucket bucket-${p.grade_bucket || 'ungraded'}`}>{p.grade_confidence}</span>
                        : <ConfidenceBadge tier={p.confidence} />}
                    </td>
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

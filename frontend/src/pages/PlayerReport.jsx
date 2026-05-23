import { useParams } from 'react-router-dom'
import { useFetch } from '../hooks/useFetch'
import { fetchPlayer } from '../api'
import StatusBanner from '../components/StatusBanner'
import PlayerHero from '../components/player/PlayerHero'
import ContractCard from '../components/player/ContractCard'
import PerformanceCard from '../components/player/PerformanceCard'
import AdvancedStatsCard from '../components/player/AdvancedStatsCard'
import NGSCard from '../components/player/NGSCard'
import OLBlockingCard from '../components/player/OLBlockingCard'
import SchemeFitCard from '../components/player/SchemeFitCard'
import InjuryCard from '../components/player/InjuryCard'
import CollegeCard from '../components/player/CollegeCard'
import ContractStructureCard from '../components/player/ContractStructureCard'
import RookieProjectionCard from '../components/player/RookieProjectionCard'

function InternalGradeCard({ grade }) {
  if (!grade) return null

  return (
    <div className="card internal-grade-card">
      <div className="card-header">
        <span className="card-title">Internal Grade v0</span>
        <span className={`grade-bucket bucket-${grade.grade_bucket || 'ungraded'}`}>
          {grade.grade_bucket || 'ungraded'}
        </span>
      </div>
      <div className="internal-grade-main">
        <span className="internal-grade-score">{grade.internal_grade ?? '-'}</span>
        <div className="internal-grade-meta">
          <span>{grade.grade_confidence || 'low'} confidence</span>
          <span>{grade.graded_seasons ?? 0} graded seasons</span>
          <span>latest {grade.latest_graded_season || '-'}</span>
        </div>
      </div>
    </div>
  )
}

function DataCoverageCard({ data }) {
  if (!data?.data_coverage && !data?.seasons?.length) return null

  const coverage = data.data_coverage || {}
  const available = Object.entries(coverage)
    .filter(([, value]) => value === true)
    .map(([key]) => key.replace(/^has_/, '').replaceAll('_', ' '))
  const seasons = data.seasons || []
  const recent = seasons.slice(-6).reverse()

  return (
    <div className="card">
      <div className="card-header">
        <span className="card-title">Local Data Coverage</span>
        {data.source === 'player_index' && <span className="text-muted">Index only</span>}
      </div>

      {available.length > 0 && (
        <div className="coverage-tags">
          {available.map(item => <span key={item}>{item}</span>)}
        </div>
      )}

      {recent.length > 0 && (
        <div className="table-wrap compact-history">
          <table>
            <thead>
              <tr>
                <th>Season</th>
                <th>Team</th>
                <th>Pos</th>
                <th>Games</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {recent.map(row => (
                <tr key={`${row.season}-${row.team}-${row.position}`}>
                  <td>{row.season}</td>
                  <td>{row.team || '-'}</td>
                  <td>{row.position || '-'}</td>
                  <td>{row.games ?? '-'}</td>
                  <td>{row.status || '-'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

export default function PlayerReport() {
  const { name } = useParams()
  const { data, loading, error } = useFetch(() => fetchPlayer(name), [name])

  if (loading || error || !data) {
    return (
      <div className="page-container">
        <StatusBanner loading={loading} error={error} empty={!data && !loading && !error} />
      </div>
    )
  }

  return (
    <div className="page-container">
      <PlayerHero data={data} />
      <InternalGradeCard grade={data.internal_grade} />
      <DataCoverageCard data={data} />
      <ContractCard cv={data.contract_value} />
      <PerformanceCard perf={data.performance} />
      <AdvancedStatsCard
        pff_advanced={data.pff_advanced}
        source={data.source}
        position={data.position}
      />
      {data.source === 'ol' && <OLBlockingCard data={data.ol_blocking} />}
      <NGSCard ngs={data.ngs_tracking} />
      <SchemeFitCard schemeFit={data.scheme_fit} />
      <InjuryCard injury={data.injury_risk} />
      <ContractStructureCard structure={data.contract_structure} />
      <CollegeCard college={data.college} recruiting={data.recruiting} />
      <RookieProjectionCard projection={data.rookie_projection} />
    </div>
  )
}

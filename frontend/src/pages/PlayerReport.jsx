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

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
        <span className="card-title">Internal Grade {grade.version || 'v1'}</span>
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
          {grade.position_group && <span>{grade.position_group}</span>}
        </div>
      </div>
    </div>
  )
}

function AvailabilityRiskCard({ risk }) {
  if (!risk || risk.availability_risk_v0 == null) return null
  const value = Math.round(risk.availability_risk_v0)

  return (
    <div className="card">
      <div className="card-header">
        <span className="card-title">Availability Risk v0</span>
        <span className="text-muted">{risk.availability_confidence_v0 || 'low'} confidence</span>
      </div>
      <div className="risk-meter">
        <div className="risk-meter-track">
          <div className="risk-meter-fill" style={{ width: `${Math.min(100, Math.max(0, value))}%` }} />
        </div>
        <span className="value-md">{value}%</span>
      </div>
      <div className="internal-grade-meta">
        <span>avg games last 3: {risk.avg_games_last3 ?? '-'}</span>
        <span>latest {risk.latest_availability_season || '-'}</span>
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

function num(value) {
  if (value == null || Number.isNaN(Number(value))) return '-'
  return Math.round(Number(value)).toLocaleString()
}

function oneDecimal(value) {
  if (value == null || Number.isNaN(Number(value))) return '-'
  return Number(value).toFixed(1)
}

function pct(value) {
  if (value == null || Number.isNaN(Number(value))) return '-'
  const n = Number(value)
  return `${(n <= 1 ? n * 100 : n).toFixed(1)}%`
}

function moneyM(value) {
  if (value == null || Number.isNaN(Number(value))) return '-'
  return `$${Number(value).toFixed(1)}M`
}

function CareerStatsCard({ career }) {
  if (!career || (!career.regular_season?.length && !career.postseason?.length)) return null
  const regular = career.regular_season || []
  const postseason = career.postseason || []
  const totals = career.totals || {}
  const allRows = [...regular, ...postseason]
  const hasAny = (keys) => allRows.some(row => keys.some(key => Number(row[key] || 0) !== 0))
  const statColumns = [
    { key: 'season', label: 'Season', value: row => row.season, always: true },
    { key: 'team', label: 'Team', value: row => row.team || '-', always: true },
    { key: 'games', label: 'G', value: row => row.games ?? '-', always: true },
    { key: 'completions', label: 'Cmp', value: row => num(row.completions), show: ['completions', 'attempts'] },
    { key: 'attempts', label: 'Att', value: row => num(row.attempts), show: ['attempts'] },
    { key: 'completion_pct', label: 'Cmp%', value: row => pct(row.completion_pct), show: ['attempts'] },
    { key: 'passing_yards', label: 'Pass Yds', value: row => num(row.passing_yards), show: ['passing_yards'] },
    { key: 'passing_tds', label: 'Pass TD', value: row => num(row.passing_tds), show: ['passing_tds'] },
    { key: 'interceptions', label: 'INT', value: row => num(row.interceptions), show: ['interceptions'] },
    { key: 'carries', label: 'Car', value: row => num(row.carries), show: ['carries'] },
    { key: 'rushing_yards', label: 'Rush Yds', value: row => num(row.rushing_yards), show: ['rushing_yards'] },
    { key: 'rushing_tds', label: 'Rush TD', value: row => num(row.rushing_tds), show: ['rushing_tds'] },
    { key: 'receptions', label: 'Rec', value: row => num(row.receptions), show: ['receptions', 'targets'] },
    { key: 'targets', label: 'Tgt', value: row => num(row.targets), show: ['targets'] },
    { key: 'receiving_yards', label: 'Rec Yds', value: row => num(row.receiving_yards), show: ['receiving_yards'] },
    { key: 'receiving_tds', label: 'Rec TD', value: row => num(row.receiving_tds), show: ['receiving_tds'] },
    { key: 'special_teams_tds', label: 'ST TD', value: row => num(row.special_teams_tds), show: ['special_teams_tds'] },
  ].filter(col => col.always || hasAny(col.show))

  const table = (title, rows) => rows.length > 0 && (
    <div style={{ marginTop: 14 }}>
      <div className="surplus-col-title">{title}</div>
      <div className="table-wrap compact-history">
        <table>
          <thead>
            <tr>
              {statColumns.map(col => <th key={col.key}>{col.label}</th>)}
            </tr>
          </thead>
          <tbody>
            {[...rows].reverse().map(row => (
              <tr key={`${title}-${row.season}-${row.team}`}>
                {statColumns.map(col => <td key={col.key}>{col.value(row)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )

  return (
    <div className="card">
      <div className="card-header">
        <span className="card-title">Career Stats</span>
        <span className="text-muted">{career.source ? 'local nflverse weekly' : 'not loaded'}</span>
      </div>
      <div className="card-grid card-grid-3">
        <div className="card-field">
          <span className="label">Regular Games</span>
          <span className="value-lg">{totals.regular_season?.games ?? 0}</span>
        </div>
        <div className="card-field">
          <span className="label">Playoff Games</span>
          <span className="value-lg">{totals.postseason?.games ?? 0}</span>
        </div>
        <div className="card-field">
          <span className="label">Regular Pass Yards</span>
          <span className="value-lg">{num(totals.regular_season?.passing_yards)}</span>
        </div>
        <div className="card-field">
          <span className="label">Completion %</span>
          <span className="value-lg">{pct(totals.regular_season?.completion_pct)}</span>
        </div>
        <div className="card-field">
          <span className="label">Special Teams TD</span>
          <span className="value-lg">{num(totals.regular_season?.special_teams_tds)}</span>
        </div>
      </div>
      {table('Regular Season', regular)}
      {table('Playoffs', postseason)}
      {career.coverage_note && <div className="preview-sources">{career.coverage_note}</div>}
    </div>
  )
}

function ReturnStatsCard({ returns }) {
  if (!returns) return null

  return (
    <div className="card">
      <div className="card-header">
        <span className="card-title">Kick / Punt Returns</span>
        <span className="text-muted">{returns.scope?.replaceAll('_', ' ') || 'return summary'}</span>
      </div>
      <div className="card-grid card-grid-3" style={{ marginBottom: 16 }}>
        <div className="card-field">
          <span className="label">Total Return Yards</span>
          <span className="value-lg">{num(returns.total_return_yards)}</span>
        </div>
        <div className="card-field">
          <span className="label">Kick Return TD</span>
          <span className="value-lg">{num(returns.kick_return_tds)}</span>
        </div>
        <div className="card-field">
          <span className="label">Punt Return TD</span>
          <span className="value-lg">{num(returns.punt_return_tds)}</span>
        </div>
      </div>
      <div className="table-wrap compact-history">
        <table>
          <thead>
            <tr>
              <th>Type</th>
              <th>Ret</th>
              <th>Yds</th>
              <th>Avg</th>
              <th>TD</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Kick</td>
              <td>{num(returns.kick_returns)}</td>
              <td>{num(returns.kick_return_yards)}</td>
              <td>{oneDecimal(returns.kick_return_avg)}</td>
              <td>{num(returns.kick_return_tds)}</td>
            </tr>
            <tr>
              <td>Punt</td>
              <td>{num(returns.punt_returns)}</td>
              <td>{num(returns.punt_return_yards)}</td>
              <td>{oneDecimal(returns.punt_return_avg)}</td>
              <td>{num(returns.punt_return_tds)}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <div className="preview-sources">
        {returns.source || 'public seed'} checked {returns.source_checked_date || '-'}.
        {returns.source_note ? ` ${returns.source_note}` : ''}
      </div>
    </div>
  )
}

function CollegeStatsCard({ stats }) {
  if (!stats) return null
  const cfbd = stats.cfbd_seasons || []
  const pff = stats.pff || {}

  const pffTable = (title, rows, columns) => rows?.length > 0 && (
    <div style={{ marginTop: 14 }}>
      <div className="surplus-col-title">{title}</div>
      <div className="table-wrap compact-history">
        <table>
          <thead>
            <tr>
              <th>Season</th>
              <th>Team</th>
              {columns.map(([label]) => <th key={label}>{label}</th>)}
            </tr>
          </thead>
          <tbody>
            {[...rows].reverse().map(row => (
              <tr key={`${title}-${row.season}-${row.team_name || row.team}`}>
                <td>{row.season}</td>
                <td>{row.team_name || row.team || '-'}</td>
                {columns.map(([label, key, fmt]) => (
                  <td key={label}>{fmt ? fmt(row[key]) : num(row[key])}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )

  return (
    <div className="card">
      <div className="card-header">
        <span className="card-title">College Stats</span>
        <span className="text-muted">{stats.college || stats.source}</span>
      </div>

      {cfbd.length > 0 && (
        <div className="table-wrap compact-history">
          <table>
            <thead>
              <tr>
                <th>Season</th>
                <th>Team</th>
                <th>Pos</th>
                <th>Pass</th>
                <th>Rush</th>
                <th>Rec</th>
                <th>Returns</th>
                <th>Defense</th>
              </tr>
            </thead>
            <tbody>
              {[...cfbd].reverse().map(row => {
                const returnYards = Number(row.kick_return_yards || 0) + Number(row.punt_return_yards || 0)
                const returnTds = Number(row.kick_return_tds || 0) + Number(row.punt_return_tds || 0)
                return (
                  <tr key={`cfbd-${row.season}-${row.team}`}>
                    <td>{row.season}</td>
                    <td>{row.team || '-'}</td>
                    <td>{row.position || '-'}</td>
                    <td>{row.passing_yards != null ? `${num(row.passing_yards)} yds / ${num(row.passing_tds)} TD / ${pct(row.passing_completion_pct)}` : '-'}</td>
                    <td>{row.rushing_yards != null ? `${num(row.rushing_yards)} yds / ${num(row.rushing_tds)} TD` : '-'}</td>
                    <td>{row.receiving_yards != null ? `${num(row.receiving_receptions)} rec / ${num(row.receiving_yards)} yds / ${num(row.receiving_tds)} TD` : '-'}</td>
                    <td>{returnYards ? `${num(returnYards)} yds / ${num(returnTds)} TD` : '-'}</td>
                    <td>{row.def_tackles != null ? `${num(row.def_tackles)} tk / ${num(row.def_sacks)} sk / ${num(row.def_interceptions)} int` : '-'}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      {pffTable('PFF NCAA Passing', pff.passing, [
        ['Cmp%', 'completion_percent', pct],
        ['Yds', 'yards'],
        ['TD', 'touchdowns'],
        ['INT', 'interceptions'],
        ['YPA', 'ypa', oneDecimal],
        ['Grade', 'grades_pass', oneDecimal],
      ])}
      {pffTable('PFF NCAA Rushing', pff.rushing, [
        ['Att', 'attempts'],
        ['Yds', 'yards'],
        ['TD', 'touchdowns'],
        ['YPA', 'ypa', oneDecimal],
      ])}
      {pffTable('PFF NCAA Receiving', pff.receiving, [
        ['Rec', 'receptions'],
        ['Targets', 'targets'],
        ['Catch%', 'caught_percent', pct],
        ['Yds', 'yards'],
        ['TD', 'touchdowns'],
      ])}
      {pffTable('PFF NCAA Defense', pff.defense, [
        ['Tk', 'tackles'],
        ['Ast', 'assists'],
        ['Sack', 'sacks', oneDecimal],
        ['INT', 'interceptions'],
        ['PBU', 'pass_break_ups'],
      ])}
      {pffTable('PFF NCAA Blocking', pff.blocking, [
        ['Games', 'player_game_count'],
        ['Pos', 'position', value => value || '-'],
      ])}

      {stats.ppa?.length > 0 && (
        <div style={{ marginTop: 14 }}>
          <div className="surplus-col-title">College PPA</div>
          <div className="coverage-tags">
            {[...stats.ppa].reverse().map(row => (
              <span key={`ppa-${row.season}-${row.team}`}>
                {row.season} {row.team}: {oneDecimal(row.avg_ppa_all)} avg
              </span>
            ))}
          </div>
        </div>
      )}

      {stats.coverage_note && <div className="preview-sources">{stats.coverage_note}</div>}
    </div>
  )
}

function CurrentContractCard({ contract }) {
  if (!contract) return null
  const year = contract.active_year || {}

  return (
    <div className="card">
      <div className="card-header">
        <span className="card-title">Current Contract</span>
        <span className="text-muted">{contract.has_2026_contract ? '2026 loaded' : 'no 2026 year found'}</span>
      </div>
      <div className="card-grid card-grid-3" style={{ marginBottom: 16 }}>
        <div className="card-field"><span className="label">Team</span><span className="value-lg">{contract.team || '-'}</span></div>
        <div className="card-field"><span className="label">Value</span><span className="value-lg">{moneyM(contract.value_m)}</span></div>
        <div className="card-field"><span className="label">APY</span><span className="value-lg">{moneyM(contract.apy_m)}</span></div>
      </div>
      <div className="stat-strip">
        <div className="stat"><span className="label">Signed</span><span className="value-sm">{contract.year_signed || '-'}</span></div>
        <div className="stat"><span className="label">Years</span><span className="value-sm">{contract.years || '-'}</span></div>
        <div className="stat"><span className="label">Guaranteed</span><span className="value-sm">{moneyM(contract.guaranteed_m)}</span></div>
        {year.year && <div className="stat"><span className="label">{year.year} Cap</span><span className="value-sm">{moneyM(year.cap_number)}</span></div>}
        {year.year && <div className="stat"><span className="label">{year.year} Cash</span><span className="value-sm">{moneyM(year.cash_paid)}</span></div>}
      </div>
    </div>
  )
}

function PreviewDetailsCard({ details }) {
  if (!details) return null
  const flags = [
    details.is_current_rookie && 'current rookie class',
    details.has_depth_chart_2026 && '2026 depth chart',
    details.has_roster_movement_2026 && 'roster movement',
    details.preview_roster_status?.replaceAll('_', ' '),
    details.team_override_applied_2026 && 'team override applied',
    details.identity_override_applied_2026 && 'identity override applied',
    details.team_conflict_2026 && 'team conflict',
    details.needs_validation && 'needs validation',
  ].filter(Boolean)

  return (
    <div className="card preview-card">
      <div className="card-header">
        <span className="card-title">2026 Preview Context</span>
        <span className="text-muted">{details.preview_confidence || 'low'} confidence</span>
      </div>
      <div className="coverage-tags">
        {flags.map(flag => <span key={flag}>{flag}</span>)}
      </div>
      <div className="preview-grid">
        <div>
          <span className="label">Preview Team</span>
          <span className="value-sm">{details.preview_team || '-'}</span>
        </div>
        <div>
          <span className="label">Local Team</span>
          <span className="value-sm">{details.latest_local_team || '-'}</span>
        </div>
        <div>
          <span className="label">Draft</span>
          <span className="value-sm">
            {details.draft_year ? `${details.draft_year} / R${details.draft_round || '-'} / P${details.draft_pick || '-'}` : '-'}
          </span>
        </div>
        <div>
          <span className="label">College</span>
          <span className="value-sm">{details.college || '-'}</span>
        </div>
      </div>
      <div className="preview-sources">
        {(details.preview_sources || '').split('|').filter(Boolean).join(' / ')}
      </div>
      {details.team_override_reason_2026 && (
        <div className="preview-sources">
          Override: {details.team_override_reason_2026}
          {details.team_override_sources_2026 ? ` (${details.team_override_sources_2026.split('|').join(' / ')})` : ''}
        </div>
      )}
      {details.identity_override_reason_2026 && (
        <div className="preview-sources">
          Identity: {details.identity_override_reason_2026}
          {details.identity_override_sources_2026 ? ` (${details.identity_override_sources_2026.split('|').join(' / ')})` : ''}
        </div>
      )}
    </div>
  )
}

function ProspectDetailsCard({ details }) {
  if (!details) return null

  const measurables = [
    ['Ht', details.height],
    ['Wt', details.weight],
    ['40', details.forty],
    ['Bench', details.bench],
    ['Vert', details.vertical],
    ['Broad', details.broad_jump],
    ['Cone', details.cone],
    ['Shuttle', details.shuttle],
  ].filter(([, value]) => value != null && value !== '')

  return (
    <div className="card preview-card">
      <div className="card-header">
        <span className="card-title">2026 Draft Prospect</span>
        <span className="text-muted">candidate context</span>
      </div>
      <div className="preview-grid">
        <div>
          <span className="label">Candidate Slot</span>
          <span className="value-sm">
            R{details.candidate_round || '-'} / P{details.candidate_pick || '-'} / {details.candidate_team || '-'}
          </span>
        </div>
        <div>
          <span className="label">College</span>
          <span className="value-sm">{details.college || '-'}</span>
        </div>
        <div>
          <span className="label">Group</span>
          <span className="value-sm">{details.position_group || details.position || '-'}</span>
        </div>
      </div>
      {measurables.length > 0 && (
        <div className="coverage-tags" style={{ marginTop: 14 }}>
          {measurables.map(([label, value]) => <span key={label}>{label}: {value}</span>)}
        </div>
      )}
      <div className="preview-sources">{details.warning}</div>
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
      <ProspectDetailsCard details={data.prospect_details} />
      <PreviewDetailsCard details={data.preview_details} />
      <InternalGradeCard grade={data.internal_grade} />
      <AvailabilityRiskCard risk={data.availability_risk} />
      <DataCoverageCard data={data} />
      <CareerStatsCard career={data.career_stats} />
      <ReturnStatsCard returns={data.return_stats} />
      <CollegeStatsCard stats={data.college_stats} />
      <CurrentContractCard contract={data.current_contract} />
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

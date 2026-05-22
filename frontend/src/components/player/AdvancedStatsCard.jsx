import QBPressureTable from './QBPressureTable'
import ReceivingStatsGrid from './ReceivingStatsGrid'
import PassRushTable from './PassRushTable'

const RECEIVING_POS = new Set(['WR', 'TE', 'RB', 'HB'])
const PASS_RUSH_POS = new Set(['DL', 'LB', 'DB', 'DE', 'DT', 'ED', 'CB', 'S', 'SS', 'FS'])

export default function AdvancedStatsCard({ pff_advanced, source, position }) {
  if (!pff_advanced || Object.keys(pff_advanced).length === 0) return null

  let title = 'PFF Advanced'
  let content = null

  if (source === 'offense' && position === 'QB') {
    title = 'QB Pressure Splits (2024)'
    content = <QBPressureTable data={pff_advanced} />
  } else if (source === 'offense' && RECEIVING_POS.has(position)) {
    title = 'Receiving Advanced (2024)'
    content = <ReceivingStatsGrid data={pff_advanced} />
  } else if (source === 'defense' || PASS_RUSH_POS.has(position)) {
    title = 'Pass Rush (2024)'
    content = <PassRushTable data={pff_advanced} />
  } else {
    return null
  }

  return (
    <div className="card">
      <div className="card-header">
        <span className="card-title">{title}</span>
      </div>
      {content}
    </div>
  )
}

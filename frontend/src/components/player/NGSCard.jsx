import { fmtNum, fmtPct } from '../../utils'

export default function NGSCard({ ngs }) {
  if (!ngs || Object.keys(ngs).length === 0) return null
  const src = ngs.source

  return (
    <div className="card">
      <div className="card-header">
        <span className="card-title">Next Gen Stats{ngs.season ? ` (${ngs.season})` : ''}</span>
        <span style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>NFL Tracking</span>
      </div>
      <div className="card-grid card-grid-3">
        {src === 'passing' && <>
          {ngs.ngs_cpae != null && (
            <div className="card-field">
              <span className="label">Comp % Above Exp</span>
              <span className="value-md" style={{ color: ngs.ngs_cpae >= 0 ? 'var(--grade-elite)' : 'var(--grade-low)' }}>
                {ngs.ngs_cpae >= 0 ? '+' : ''}{fmtNum(ngs.ngs_cpae, 1)}%
              </span>
              <span className="text-muted" style={{ fontSize: '0.74rem' }}>vs. avg QB expectation</span>
            </div>
          )}
          {ngs.ngs_aggressiveness != null && (
            <div className="card-field">
              <span className="label">Aggressiveness</span>
              <span className="value-md">{fmtPct(ngs.ngs_aggressiveness)}</span>
              <span className="text-muted" style={{ fontSize: '0.74rem' }}>into tight windows</span>
            </div>
          )}
          {ngs.ngs_avg_air_yards != null && (
            <div className="card-field">
              <span className="label">Avg Air Yards</span>
              <span className="value-md">{fmtNum(ngs.ngs_avg_air_yards, 1)}</span>
              <span className="text-muted" style={{ fontSize: '0.74rem' }}>intended depth / attempt</span>
            </div>
          )}
        </>}

        {src === 'receiving' && <>
          {ngs.ngs_avg_separation != null && (
            <div className="card-field">
              <span className="label">Avg Separation</span>
              <span className="value-md">{fmtNum(ngs.ngs_avg_separation, 1)} yds</span>
              <span className="text-muted" style={{ fontSize: '0.74rem' }}>at time of catch</span>
            </div>
          )}
          {ngs.ngs_yac_above_exp != null && (
            <div className="card-field">
              <span className="label">YAC Above Exp</span>
              <span className="value-md" style={{ color: ngs.ngs_yac_above_exp >= 0 ? 'var(--grade-elite)' : 'var(--grade-low)' }}>
                {ngs.ngs_yac_above_exp >= 0 ? '+' : ''}{fmtNum(ngs.ngs_yac_above_exp, 2)}
              </span>
            </div>
          )}
        </>}

        {src === 'rushing' && <>
          {ngs.ngs_ryoe_per_att != null && (
            <div className="card-field">
              <span className="label">RYOE / Carry</span>
              <span className="value-md" style={{ color: ngs.ngs_ryoe_per_att >= 0 ? 'var(--grade-elite)' : 'var(--grade-low)' }}>
                {ngs.ngs_ryoe_per_att >= 0 ? '+' : ''}{fmtNum(ngs.ngs_ryoe_per_att, 2)}
              </span>
              <span className="text-muted" style={{ fontSize: '0.74rem' }}>rushing yds over expectation</span>
            </div>
          )}
          {ngs.ngs_efficiency != null && (
            <div className="card-field">
              <span className="label">Efficiency</span>
              <span className="value-md">{fmtNum(ngs.ngs_efficiency, 2)}</span>
            </div>
          )}
        </>}
      </div>
    </div>
  )
}

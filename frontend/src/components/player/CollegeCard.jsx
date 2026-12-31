import { fmtNum } from '../../utils'

function Stars({ count }) {
  if (count == null) return <span className="text-muted">—</span>
  const n = Math.round(Number(count))
  return (
    <span className="stars">
      {[1,2,3,4,5].map(i => (
        <span key={i} className={i <= n ? 'star-on' : 'star-off'}>★</span>
      ))}
    </span>
  )
}

export default function CollegeCard({ college, recruiting }) {
  const hasCollege = college && (college.preDraftGrade != null || college.college_ppa_avg != null)
  const hasRecruiting = recruiting && (recruiting.recruiting_stars != null || recruiting.recruiting_ranking != null)
  if (!hasCollege && !hasRecruiting) return null

  return (
    <div className="card">
      <div className="card-header">
        <span className="card-title">College &amp; Recruiting</span>
      </div>
      <div className="card-grid card-grid-2">
        {hasRecruiting && (
          <div>
            <p className="label" style={{ marginBottom: 10 }}>Recruiting</p>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <div className="card-field">
                <span className="label">Stars</span>
                <Stars count={recruiting.recruiting_stars} />
              </div>
              {recruiting.recruiting_ranking != null && (
                <div className="card-field">
                  <span className="label">National Rank</span>
                  <span className="value-sm">#{recruiting.recruiting_ranking.toLocaleString()}</span>
                </div>
              )}
              {recruiting.recruit_year != null && (
                <div className="card-field">
                  <span className="label">Class</span>
                  <span className="value-sm">{recruiting.recruit_year}</span>
                </div>
              )}
            </div>
          </div>
        )}
        {hasCollege && (
          <div>
            <p className="label" style={{ marginBottom: 10 }}>Pre-Draft</p>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {college.preDraftGrade != null && (
                <div className="card-field">
                  <span className="label">Pre-Draft Grade (CollegeFootballData)</span>
                  <span className="value-sm">{fmtNum(college.preDraftGrade, 0)}</span>
                </div>
              )}
              {college.college_ppa_avg != null && (
                <div className="card-field">
                  <span className="label">College PPA Avg</span>
                  <span className="value-sm">{fmtNum(college.college_ppa_avg, 3)}</span>
                </div>
              )}
              {college.draft_year != null && (
                <div className="card-field">
                  <span className="label">Draft Class</span>
                  <span className="value-sm">{college.draft_year}</span>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

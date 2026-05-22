export default function SchemeFitCard({ schemeFit }) {
  if (!schemeFit || Object.keys(schemeFit).length === 0) return null

  const entries = Object.entries(schemeFit)
    .filter(([, v]) => v != null)
    .sort(([, a], [, b]) => b - a)

  if (entries.length === 0) return null

  const max = Math.max(...entries.map(([, v]) => v), 1)

  return (
    <div className="card">
      <div className="card-header">
        <span className="card-title">Scheme Fit</span>
      </div>
      {entries.map(([scheme, score]) => (
        <div key={scheme} className="scheme-row">
          <span className="scheme-name">{scheme.replace(/_/g, ' ')}</span>
          <div className="scheme-track">
            <div className="scheme-fill" style={{ width: `${(score / max) * 100}%` }} />
          </div>
          <span className="scheme-score">{Math.round(score)}</span>
        </div>
      ))}
    </div>
  )
}

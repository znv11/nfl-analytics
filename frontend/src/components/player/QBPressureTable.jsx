import { fmtNum, fmtPct, fmtGrade } from '../../utils'
import GradeBar from '../GradeBar'

export default function QBPressureTable({ data }) {
  if (!data) return null
  const {
    pressure_grades_pass, no_pressure_grades_pass, blitz_grades_pass,
    pressure_completion_percent, no_pressure_completion_percent,
    pressure_btt_rate, no_pressure_btt_rate,
    pressure_twp_rate, no_pressure_twp_rate,
    pressure_dropbacks, no_pressure_dropbacks,
  } = data

  return (
    <div className="pressure-table">
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Situation</th>
              <th>PFF Grade</th>
              <th>Comp %</th>
              <th>BTT Rate</th>
              <th>TWP Rate</th>
              <th>Dropbacks</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td style={{ color: 'var(--grade-low)', fontWeight: 600 }}>Under Pressure</td>
              <td><GradeBar grade={pressure_grades_pass} inline /></td>
              <td>{fmtPct(pressure_completion_percent)}</td>
              <td>{fmtPct(pressure_btt_rate)}</td>
              <td>{fmtPct(pressure_twp_rate)}</td>
              <td>{fmtNum(pressure_dropbacks, 0)}</td>
            </tr>
            <tr>
              <td style={{ color: 'var(--grade-elite)', fontWeight: 600 }}>Clean Pocket</td>
              <td><GradeBar grade={no_pressure_grades_pass} inline /></td>
              <td>{fmtPct(no_pressure_completion_percent)}</td>
              <td>{fmtPct(no_pressure_btt_rate)}</td>
              <td>{fmtPct(no_pressure_twp_rate)}</td>
              <td>{fmtNum(no_pressure_dropbacks, 0)}</td>
            </tr>
            {blitz_grades_pass != null && (
              <tr>
                <td style={{ color: 'var(--grade-mid)', fontWeight: 600 }}>Vs. Blitz</td>
                <td><GradeBar grade={blitz_grades_pass} inline /></td>
                <td colSpan={4} style={{ color: 'var(--text-muted)', fontSize: '0.8rem' }}>grade only</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      <p style={{ fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: 8 }}>
        BTT = Big Time Throw rate &nbsp;|&nbsp; TWP = Turnover Worthy Play rate
      </p>
    </div>
  )
}

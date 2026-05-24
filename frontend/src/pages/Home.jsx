import { Link } from 'react-router-dom'
import SearchBar from '../components/SearchBar'

export default function Home() {
  return (
    <div className="home">
      <div className="home-logo">NFL<span>Analytics</span></div>
      <p className="home-sub">
        Search NFL players, 2026 draft prospects, internal grades, and roster preview context.
      </p>
      <div className="home-search">
        <SearchBar
          placeholder="Search players or prospects (e.g. Fernando Mendoza, T.J. Watt...)"
          variant="hero"
        />
      </div>
      <div className="home-links">
        <Link to="/rankings" className="home-link">Value Rankings</Link>
        <Link to="/teams" className="home-link">Team Overview</Link>
        <Link to="/rookies" className="home-link">Draft Class</Link>
      </div>
    </div>
  )
}

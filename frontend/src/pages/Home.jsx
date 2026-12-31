import { Link } from 'react-router-dom'
import SearchBar from '../components/SearchBar'

export default function Home() {
  return (
    <div className="home">
      <div className="home-logo">NFL<span>Analytics</span></div>
      <p className="home-sub">
        Search NFL players and the 2026 draft class, or browse 2026 team rosters and schedules.
      </p>
      <div className="home-search">
        <SearchBar
          placeholder="Search players or draft picks (e.g. Fernando Mendoza, T.J. Watt...)"
          variant="hero"
        />
      </div>
      <div className="home-links">
        <Link to="/teams" className="home-link">Teams</Link>
        <Link to="/rookies" className="home-link">Draft Class</Link>
        <Link to="/preview" className="home-link">Preview Watchlist</Link>
      </div>
    </div>
  )
}

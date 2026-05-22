import { Link } from 'react-router-dom'
import SearchBar from '../components/SearchBar'

export default function Home() {
  return (
    <div className="home">
      <div className="home-logo">NFL<span>Analytics</span></div>
      <p className="home-sub">
        Search any player or team — PFF grades, cap data, and four predictive models.
      </p>
      <div className="home-search">
        <SearchBar
          placeholder="Search any player (e.g. T.J. Watt, Jalen Hurts...)"
          variant="hero"
        />
      </div>
      <div className="home-links">
        <Link to="/rankings" className="home-link">Value Rankings</Link>
        <Link to="/teams" className="home-link">Team Overview</Link>
        <Link to="/rookies" className="home-link">Rookie Projections</Link>
      </div>
    </div>
  )
}

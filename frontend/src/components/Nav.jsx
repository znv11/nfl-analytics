import { NavLink } from 'react-router-dom'
import SearchBar from './SearchBar'

export default function Nav() {
  return (
    <nav className="nav">
      <NavLink to="/" className="nav-logo" style={{ textDecoration: 'none' }}>
        NFL<span>Analytics</span>
      </NavLink>
      <div className="nav-links">
        <NavLink to="/rankings" className={({ isActive }) => isActive ? 'active' : ''}>Rankings</NavLink>
        <NavLink to="/teams"    className={({ isActive }) => isActive ? 'active' : ''}>Teams</NavLink>
        <NavLink to="/rookies"  className={({ isActive }) => isActive ? 'active' : ''}>Draft</NavLink>
        <NavLink to="/preview"  className={({ isActive }) => isActive ? 'active' : ''}>Preview</NavLink>
      </div>
      <div className="nav-search">
        <SearchBar placeholder="Search player..." variant="compact" />
      </div>
    </nav>
  )
}

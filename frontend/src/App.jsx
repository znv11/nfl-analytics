import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import Nav from './components/Nav'
import Home from './pages/Home'
import PlayerReport from './pages/PlayerReport'
import Rankings from './pages/Rankings'
import PreviewWatchlist from './pages/PreviewWatchlist'
import Rookies from './pages/Rookies'
import TeamDetail from './pages/TeamDetail'
import Teams from './pages/Teams'

function App() {
  return (
    <BrowserRouter>
      <Nav />
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/player/:name" element={<PlayerReport />} />
        <Route path="/rankings" element={<Rankings />} />
        <Route path="/preview" element={<PreviewWatchlist />} />
        <Route path="/rookies" element={<Rookies />} />
        <Route path="/team/:abbr" element={<TeamDetail />} />
        <Route path="/teams" element={<Teams />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  )
}

export default App

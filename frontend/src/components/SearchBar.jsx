import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { searchPlayers } from '../api'

function suggestionBadge(player) {
  if (player.result_type === 'draft_prospect') return { text: '2026 Draft', tone: 'preview' }
  if (player.preview_roster_status === 'free_agent') return { text: 'Free Agent', tone: 'preview' }
  if (player.preview_roster_status === 'unassigned_rookie_preview') return { text: 'Unassigned', tone: 'preview' }
  if (player.preview_roster_status === 'retired_before_nfl_roster') return { text: 'Retired', tone: 'preview' }
  if (player.team_conflict_2026 || player.needs_validation) return { text: 'Needs Check', tone: 'preview' }
  if (player.preview_status?.includes('rookie')) return { text: '2025 Rookie', tone: 'preview' }
  if (player.result_type === 'preview_player' || player.preview_status?.includes('preview_only')) return { text: '2026 Preview', tone: 'preview' }
  if (player.preview_status?.includes('depth')) return { text: '2026 Depth', tone: 'preview' }
  if (player.is_current) return { text: 'Current', tone: 'current' }
  return null
}

export default function SearchBar({ placeholder = 'Search player...', variant = 'compact', initialValue = '' }) {
  const [query, setQuery] = useState(initialValue)
  const [suggestions, setSuggestions] = useState([])
  const [activeIndex, setActiveIndex] = useState(-1)
  const [open, setOpen] = useState(false)
  const navigate = useNavigate()
  const inputRef = useRef(null)
  const wrapRef = useRef(null)

  useEffect(() => {
    const q = query.trim()
    if (q.length < 2) {
      return undefined
    }

    const timer = window.setTimeout(async () => {
      const { data } = await searchPlayers(q, variant === 'hero' ? 10 : 6)
      const players = data?.players || []
      setSuggestions(players)
      setOpen(players.length > 0)
      setActiveIndex(-1)
    }, 140)

    return () => window.clearTimeout(timer)
  }, [query, variant])

  useEffect(() => {
    function handleClick(e) {
      if (wrapRef.current && !wrapRef.current.contains(e.target)) {
        setOpen(false)
      }
    }
    document.addEventListener('mousedown', handleClick)
    return () => document.removeEventListener('mousedown', handleClick)
  }, [])

  function goToPlayer(player) {
    const target = player?.player_key || query.trim()
    if (!target) return
    setOpen(false)
    navigate(`/player/${encodeURIComponent(target)}`)
  }

  function handleSubmit(e) {
    e.preventDefault()
    if (activeIndex >= 0 && suggestions[activeIndex]) {
      goToPlayer(suggestions[activeIndex])
      return
    }
    const q = query.trim()
    if (!q) return
    navigate(`/player/${encodeURIComponent(q)}`)
  }

  function handleChange(e) {
    const value = e.target.value
    setQuery(value)
    if (value.trim().length < 2) {
      setSuggestions([])
      setOpen(false)
      setActiveIndex(-1)
    }
  }

  function handleKeyDown(e) {
    if (!open || suggestions.length === 0) return
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setActiveIndex(i => Math.min(i + 1, suggestions.length - 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setActiveIndex(i => Math.max(i - 1, 0))
    } else if (e.key === 'Escape') {
      setOpen(false)
      setActiveIndex(-1)
    }
  }

  return (
    <form
      ref={wrapRef}
      className={`search-wrap${variant === 'hero' ? ' search-hero' : ''}`}
      onSubmit={handleSubmit}
    >
      <input
        ref={inputRef}
        type="text"
        value={query}
        onChange={handleChange}
        onFocus={() => suggestions.length > 0 && setOpen(true)}
        onKeyDown={handleKeyDown}
        placeholder={placeholder}
        autoComplete="off"
        spellCheck={false}
      />
      {open && suggestions.length > 0 && (
        <div className="search-suggestions">
          {suggestions.map((player, index) => (
            (() => {
              const badge = suggestionBadge(player)
              return (
            <button
              className={`search-suggestion${index === activeIndex ? ' active' : ''}`}
              key={player.player_key}
              type="button"
              onMouseDown={e => e.preventDefault()}
              onClick={() => goToPlayer(player)}
            >
              <span className="suggestion-main">
                <span className="suggestion-name">{player.player_name}</span>
                <span className="suggestion-meta">
                  {player.position || 'UNK'} - {player.team || 'FA'} - {player.first_season || '-'}-{player.last_season || '-'}
                </span>
              </span>
              {badge && <span className={badge.tone === 'current' ? 'suggestion-current' : 'suggestion-preview'}>{badge.text}</span>}
            </button>
              )
            })()
          ))}
        </div>
      )}
    </form>
  )
}

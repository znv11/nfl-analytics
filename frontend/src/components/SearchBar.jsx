import { useState, useRef } from 'react'
import { useNavigate } from 'react-router-dom'

export default function SearchBar({ placeholder = 'Search player...', variant = 'compact', initialValue = '' }) {
  const [query, setQuery] = useState(initialValue)
  const navigate = useNavigate()
  const inputRef = useRef(null)

  function handleSubmit(e) {
    e.preventDefault()
    const q = query.trim()
    if (!q) return
    navigate(`/player/${encodeURIComponent(q)}`)
  }

  return (
    <form className={`search-wrap${variant === 'hero' ? ' search-hero' : ''}`} onSubmit={handleSubmit}>
      <input
        ref={inputRef}
        type="text"
        value={query}
        onChange={e => setQuery(e.target.value)}
        placeholder={placeholder}
        autoComplete="off"
        spellCheck={false}
      />
    </form>
  )
}

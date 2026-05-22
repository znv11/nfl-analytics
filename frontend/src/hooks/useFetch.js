import { useState, useEffect } from 'react'

export function useFetch(fetchFn, deps) {
  const [state, setState] = useState({ data: null, loading: true, error: null })

  useEffect(() => {
    let cancelled = false
    setState({ data: null, loading: true, error: null })
    fetchFn().then(({ data, error }) => {
      if (!cancelled) setState({ data, loading: false, error })
    })
    return () => { cancelled = true }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)

  return state
}

export default function StatusBanner({ loading, error, empty, emptyMessage = 'No results found.' }) {
  if (loading) {
    return (
      <div className="status-banner">
        <div className="spinner" />
        <span className="text-muted">Loading...</span>
      </div>
    )
  }
  if (error) {
    const is404 = error.status === 404
    return (
      <div className="status-banner">
        <div className="error-card">
          <div className="error-title">{is404 ? 'Not Found' : 'Something went wrong'}</div>
          <div className="error-msg">{error.message}</div>
        </div>
      </div>
    )
  }
  if (empty) {
    return (
      <div className="status-banner">
        <span className="empty-msg">{emptyMessage}</span>
      </div>
    )
  }
  return null
}

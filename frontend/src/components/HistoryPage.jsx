import { useEffect, useState } from "react";

function authHeaders(token, extra = {}) {
  return { ...extra, Authorization: `Bearer ${token}` };
}

export default function HistoryPage({ apiBase, token, t, onAuthExpired }) {
  const [items, setItems] = useState([]);
  const [page, setPage] = useState(1);
  const [pageSize] = useState(20);
  const [total, setTotal] = useState(0);
  const [selected, setSelected] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function request(path, options = {}) {
    const response = await fetch(`${apiBase}${path}`, {
      ...options,
      headers: authHeaders(token, options.headers),
    });
    if (response.status === 401) {
      onAuthExpired();
      throw new Error(t.sessionExpired);
    }
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || t.historyRequestFailed);
    return data;
  }

  async function loadPage(nextPage = page) {
    setBusy(true);
    setError("");
    try {
      const data = await request(`/me/history?page=${nextPage}&page_size=${pageSize}`);
      setItems(data.items);
      setTotal(data.total);
      setPage(nextPage);
    } catch (err) {
      setError(err.message || t.historyRequestFailed);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    loadPage(1);
  }, [apiBase, token]);

  async function openItem(id) {
    setError("");
    try {
      setSelected(await request(`/me/history/${id}`));
    } catch (err) {
      setError(err.message || t.historyRequestFailed);
    }
  }

  async function deleteItem(id) {
    if (!window.confirm(t.confirmDeleteHistory)) return;
    setError("");
    try {
      await request(`/me/history/${id}`, { method: "DELETE" });
      if (selected?.id === id) setSelected(null);
      await loadPage(page);
    } catch (err) {
      setError(err.message || t.historyRequestFailed);
    }
  }

  async function clearHistory() {
    if (!window.confirm(t.confirmClearHistory)) return;
    setError("");
    try {
      await request("/me/history", { method: "DELETE" });
      setSelected(null);
      setItems([]);
      setTotal(0);
      setPage(1);
    } catch (err) {
      setError(err.message || t.historyRequestFailed);
    }
  }

  const pageCount = Math.max(1, Math.ceil(total / pageSize));

  return (
    <section className="account-panel">
      <div className="account-heading">
        <div>
          <h2>{t.historyTitle}</h2>
          <p className="muted-msg">{t.historySubtitle}</p>
        </div>
        {total > 0 && (
          <button type="button" className="ghost" onClick={clearHistory} disabled={busy}>
            {t.clearHistory}
          </button>
        )}
      </div>
      {error && <div className="error-box" role="alert">{error}</div>}
      {busy ? (
        <p className="muted-msg" role="status">{t.historyLoading}</p>
      ) : items.length === 0 ? (
        <p className="muted-msg">{t.historyEmpty}</p>
      ) : (
        <ul className="history-list">
          {items.map((item) => (
            <li className="card history-item" key={item.id}>
              <div className="history-item-head">
                <strong>{item.verdict}</strong>
                <span className="pill">{item.check_type}</span>
                <span className="report-id">{item.confidence}%</span>
              </div>
              <p className="report-content">{item.content || t.historyNoClaim}</p>
              <time className="report-id" dateTime={item.created_at}>
                {item.created_at ? new Date(item.created_at).toLocaleString() : ""}
              </time>
              <div className="history-actions">
                <button type="button" className="ghost small" onClick={() => openItem(item.id)}>
                  {t.historyOpen}
                </button>
                <button type="button" className="ghost small" onClick={() => deleteItem(item.id)}>
                  {t.historyDelete}
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
      {pageCount > 1 && (
        <div className="history-pagination">
          <button type="button" className="ghost" disabled={page <= 1 || busy} onClick={() => loadPage(page - 1)}>
            {t.previousPage}
          </button>
          <span>{t.pageLabel} {page} / {pageCount}</span>
          <button type="button" className="ghost" disabled={page >= pageCount || busy} onClick={() => loadPage(page + 1)}>
            {t.nextPage}
          </button>
        </div>
      )}
      {selected && (
        <article className="card history-detail">
          <h3>{t.historyDetail}</h3>
          <p className="report-content">{selected.content || t.historyNoClaim}</p>
          <p><strong>{selected.verdict}</strong> · {selected.confidence}%</p>
          <h3>{t.whyHeading}</h3>
          {selected.reasons.length ? (
            <ul className="reasons-list">{selected.reasons.map((reason, i) => <li key={i}>{reason}</li>)}</ul>
          ) : <p className="muted-msg">{t.noReasons}</p>}
          {selected.sources.length > 0 && (
            <>
              <h3>{t.sourcesHeading}</h3>
              <ul className="sources-list">
                {selected.sources.map((source, i) => (
                  <li key={i}>
                    {source.url ? <a href={source.url} target="_blank" rel="noreferrer">{source.publisher || source.url}</a> : source.publisher || t.sourceLabel}
                  </li>
                ))}
              </ul>
            </>
          )}
        </article>
      )}
    </section>
  );
}

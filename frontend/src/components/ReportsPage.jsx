import { useEffect, useState } from "react";
import { VerdictBadge } from "./ResultCard";

export default function ReportsPage({ apiBase, t }) {
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  async function loadReports() {
    setLoading(true);
    setError("");
    try {
      const res = await fetch(`${apiBase}/reports`);
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || t.errBackend);
      setItems(Array.isArray(data) ? data : []);
    } catch (e) {
      setError(e.message || t.errBackend);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadReports();
  }, [apiBase]);

  return (
    <section className="reports-section" aria-label={t.reportsTitle}>
      <div className="reports-header">
        <div>
          <h2>{t.reportsTitle}</h2>
          <p className="sub">{t.reportsSub}</p>
        </div>
        <button type="button" className="ghost small" onClick={loadReports} disabled={loading}>
          {t.reportsRefresh}
        </button>
      </div>

      {error && (
        <div className="error-box" role="alert">
          {error}
        </div>
      )}

      {loading ? (
        <p className="muted-msg">{t.reportsLoading}</p>
      ) : items.length === 0 ? (
        <div className="card">
          <p className="muted-msg">{t.reportsEmpty}</p>
        </div>
      ) : (
        <ul className="reports-list">
          {items.map((item) => (
            <li key={item.id} className="card report-item">
              <div className="report-item-top">
                <VerdictBadge verdict={item.verdict} t={t} />
                <span className="report-id">#{item.id}</span>
              </div>
              <p className="report-content">{item.content || "—"}</p>
              {item.note && <p className="report-note">{item.note}</p>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

import { useEffect, useState } from "react";
import VoiceOutput from "./VoiceOutput";

const VERDICT_META = {
  Real: { color: "#22c55e", bg: "rgba(34, 197, 94, 0.14)", border: "#16a34a", symbol: "✓" },
  Fake: { color: "#ef4444", bg: "rgba(239, 68, 68, 0.14)", border: "#dc2626", symbol: "✕" },
  Uncertain: { color: "#f59e0b", bg: "rgba(245, 158, 11, 0.14)", border: "#d97706", symbol: "?" },
};

export function VerdictBadge({ verdict, t }) {
  const style = VERDICT_META[verdict] || VERDICT_META.Uncertain;
  const label =
    verdict === "Real"
      ? t.verdictReal
      : verdict === "Fake"
      ? t.verdictFake
      : t.verdictUncertain;

  return (
    <span
      className="verdict-badge"
      style={{
        color: style.color,
        backgroundColor: style.bg,
        borderColor: style.border,
      }}
    >
      <span aria-hidden="true">{style.symbol}</span>
      <span>{label}</span>
    </span>
  );
}

export default function ResultCard({
  result,
  t,
  uiLang,
  onReport,
  reporting,
  reported,
  apiBase,
  token,
  claimText,
  checkType,
}) {
  const [includeClaim, setIncludeClaim] = useState(!["image", "video"].includes(checkType));
  const [sharing, setSharing] = useState(false);
  const [share, setShare] = useState(null);
  const [shareError, setShareError] = useState("");

  useEffect(() => {
    setIncludeClaim(!["image", "video"].includes(checkType));
    setShare(null);
    setShareError("");
  }, [result, checkType]);

  if (!result) return null;
  const verdictStyle = "var(--gold)";

  async function createShare() {
    setSharing(true);
    setShareError("");
    try {
      const headers = { "Content-Type": "application/json" };
      if (token) headers.Authorization = `Bearer ${token}`;
      const response = await fetch(`${apiBase}/card`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          verdict: result.verdict,
          confidence: result.confidence,
          fake_score: result.fake_score,
          reasons: result.reasons || [],
          sources: result.sources || [],
          check_type: checkType,
          include_claim: includeClaim,
          claim_text: includeClaim ? claimText : "",
          title: includeClaim ? result.title || "" : "",
        }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || t.shareError);
      if (!data.public_id || !data.share_url || !data.card_url) {
        throw new Error(t.shareError);
      }
      setShare(data);
    } catch (error) {
      setShareError(error.message || t.shareError);
    } finally {
      setSharing(false);
    }
  }

  async function copyShareLink() {
    try {
      await navigator.clipboard.writeText(share.share_url);
      setShareError("");
    } catch {
      setShareError(t.shareCopyError);
    }
  }

  async function downloadCard() {
    try {
      const response = await fetch(share.card_url);
      if (!response.ok) throw new Error(t.shareDownloadError);
      const objectUrl = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = objectUrl;
      link.download = `truthlens-${share.public_id}.png`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
      setShareError("");
    } catch {
      setShareError(t.shareDownloadError);
    }
  }

  async function revokeShare() {
    try {
      const headers = { "Content-Type": "application/json" };
      if (token) headers.Authorization = `Bearer ${token}`;
      const response = await fetch(`${apiBase}/r/${encodeURIComponent(share.public_id)}`, {
        method: "DELETE",
        headers,
        body: JSON.stringify({ delete_token: share.delete_token || "" }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(data.detail || t.shareError);
      if (data.deleted !== true) throw new Error(t.shareError);
      setShare(null);
    } catch (error) {
      setShareError(error.message || t.shareError);
    }
  }

  return (
    <section className="card" aria-live="polite">
      <div className="result-header">
        <VerdictBadge verdict={result.verdict} t={t} />
        <span className="conf-text">
          {result.confidence}
          {t.confidenceLabel}
        </span>
      </div>

      <div
        className="conf-bar-track"
        role="progressbar"
        aria-valuenow={result.confidence}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={t.confidenceLabel}
      >
        <div
          className="conf-bar-fill"
          style={{ width: `${result.confidence}%`, backgroundColor: verdictStyle }}
        />
      </div>

      {result.title && (
        <div className="article-title-box">
          <span className="article-title-label">{t.pageTitleLabel}</span>
          <p className="article-title-text">
            {result.url ? (
              <a href={result.url} target="_blank" rel="noreferrer">
                {result.title}
              </a>
            ) : (
              result.title
            )}
          </p>
        </div>
      )}

      {result.translated_text && (
        <div className="article-title-box">
          <span className="article-title-label">
            {t.translatedClaimLabel} ({result.detected_lang})
          </span>
          <p className="article-title-text">{result.translated_text}</p>
        </div>
      )}

      <div className="meta-pills">
        {result.detected_lang && (
          <span className="pill">
            {t.detectedLangLabel}: {result.detected_lang.toUpperCase()}
          </span>
        )}
        {result.media_model_score !== undefined && (
          <span className="pill">
            {t.aiScorePill}: {Math.round(result.media_model_score * 100)}%
          </span>
        )}
        {result.video_avg_score !== undefined && (
          <>
            <span className="pill">
              {t.videoAvgPill}: {Math.round(result.video_avg_score * 100)}%
            </span>
            <span className="pill">
              {t.videoMaxPill}: {Math.round(result.video_max_score * 100)}%
            </span>
            <span className="pill">
              {t.videoFramesPill}: {result.video_fake_frames}/{result.video_total_frames}
            </span>
          </>
        )}
        {result.dimensions && (
          <span className="pill">
            {t.resolutionPill}: {result.dimensions}
          </span>
        )}
        <span className="pill">
          {t.combinedScorePill}: {Math.round(result.fake_score * 100)}%
        </span>
      </div>

      <h3>{t.whyHeading}</h3>
      <ul className="reasons-list">
        {result.reasons.map((r, i) => (
          <li key={i}>{r}</li>
        ))}
      </ul>

      {result.web_pages?.length > 0 && (
        <>
          <h3>{t.webPagesHeading}</h3>
          <ul className="sources-list">
            {result.web_pages.map((p, i) => (
              <li key={i}>
                <a href={p.url} target="_blank" rel="noreferrer">
                  {p.title || p.url}
                </a>
                {p.year ? ` (${t.dateHintPrefix}: ${p.year})` : ""}
              </li>
            ))}
          </ul>
        </>
      )}

      {result.sources?.length > 0 && (
        <>
          <h3>{t.sourcesHeading}</h3>
          <ul className="sources-list">
            {result.sources.map((s, i) => (
              <li key={i}>
                <a href={s.url} target="_blank" rel="noreferrer">
                  {s.publisher || "Source"}
                </a>
                {s.rating ? `: ${s.rating}` : ""}
              </li>
            ))}
          </ul>
        </>
      )}

      <VoiceOutput result={result} uiLang={uiLang} t={t} />

      <div className="card-footer">
        <div className="share-controls">
          <label className="share-claim-option">
            <input
              type="checkbox"
              checked={includeClaim}
              disabled={Boolean(share)}
              onChange={(event) => setIncludeClaim(event.target.checked)}
            />
            {t.shareIncludeClaim}
          </label>
          {!share ? (
            <button type="button" className="ghost" onClick={createShare} disabled={sharing}>
              {sharing ? t.shareCreating : t.shareResult}
            </button>
          ) : (
            <>
              <a className="share-link" href={share.share_url} target="_blank" rel="noreferrer">
                {share.share_url}
              </a>
              <div className="share-actions">
                <button type="button" className="ghost" onClick={downloadCard}>
                  {t.shareDownload}
                </button>
                <button type="button" className="ghost" onClick={copyShareLink}>
                  {t.shareCopy}
                </button>
                <a
                  className="ghost"
                  href={`https://wa.me/?text=${encodeURIComponent(share.share_url)}`}
                  target="_blank"
                  rel="noreferrer"
                >
                  {t.shareWhatsApp}
                </a>
                <button type="button" className="ghost" onClick={revokeShare}>
                  {t.shareRevoke}
                </button>
              </div>
            </>
          )}
          {shareError && <p className="share-error" role="alert">{shareError}</p>}
        </div>
        <button
          type="button"
          className="ghost"
          onClick={onReport}
          disabled={reporting || reported}
        >
          {reported ? t.reportedBtn : reporting ? t.reportingBtn : t.reportBtn}
        </button>
      </div>
    </section>
  );
}

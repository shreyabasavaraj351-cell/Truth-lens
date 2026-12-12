import { useEffect, useState } from "react";
import AuthPage from "./components/AuthPage";
import CheckTabs from "./components/CheckTabs";
import Header from "./components/Header";
import HistoryPage from "./components/HistoryPage";
import MediaUploadPanel from "./components/MediaUploadPanel";
import ProfilePage from "./components/ProfilePage";
import ReportsPage from "./components/ReportsPage";
import ResultCard from "./components/ResultCard";
import VoiceInput from "./components/VoiceInput";
import { TRANSLATIONS } from "./i18n";

const API = import.meta.env.VITE_API || "http://localhost:8000";

function storedToken() {
  try {
    return sessionStorage.getItem("truthlens_token") || "";
  } catch {
    return "";
  }
}

export default function App() {
  const [uiLang, setUiLang] = useState("en");
  const [page, setPage] = useState("check");
  const [tab, setTab] = useState("text");
  const [authToken, setAuthToken] = useState(storedToken);
  const [user, setUser] = useState(null);
  const [authNotice, setAuthNotice] = useState("");

  const [text, setText] = useState("");
  const [urlInput, setUrlInput] = useState("");
  const [caption, setCaption] = useState("");
  const [file, setFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [mediaMeta, setMediaMeta] = useState("");

  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [reported, setReported] = useState(false);
  const [reporting, setReporting] = useState(false);

  const t = TRANSLATIONS[uiLang] || TRANSLATIONS.en;

  useEffect(() => {
    if (!authToken) {
      setUser(null);
      return undefined;
    }
    let active = true;
    fetch(`${API}/auth/me`, { headers: { Authorization: `Bearer ${authToken}` } })
      .then(async (response) => {
        if (response.status === 401) {
          sessionStorage.removeItem("truthlens_token");
          if (active) {
            setAuthToken("");
            setUser(null);
            setAuthNotice(t.sessionExpired);
          }
          return null;
        }
        if (!response.ok) throw new Error(t.profileRequestFailed);
        return response.json();
      })
      .then((data) => {
        if (active && data) setUser(data);
      })
      .catch(() => {
        if (active) setAuthNotice(t.errBackend);
      });
    return () => {
      active = false;
    };
  }, [authToken]);

  function clearAuth() {
    sessionStorage.removeItem("truthlens_token");
    setAuthToken("");
    setUser(null);
  }

  function handleLogout() {
    clearAuth();
    setAuthNotice("");
    setPage("check");
  }

  async function handleAuthenticated(data) {
    sessionStorage.setItem("truthlens_token", data.access_token);
    setAuthToken(data.access_token);
    setUser(data.user);
    setAuthNotice("");
    setPage("check");
  }

  function handleAuthExpired() {
    clearAuth();
    setAuthNotice(t.sessionExpired);
    setPage("login");
  }

  async function apiFetch(path, options = {}) {
    const headers = new Headers(options.headers || {});
    if (authToken) headers.set("Authorization", `Bearer ${authToken}`);
    const response = await fetch(`${API}${path}`, { ...options, headers });
    if (response.status === 401 && authToken) handleAuthExpired();
    return response;
  }

  useEffect(() => {
    if (!file) {
      setPreviewUrl("");
      setMediaMeta("");
      return;
    }
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  function handleTabChange(nextTab) {
    setTab(nextTab);
    setError("");
    setResult(null);
    setReported(false);
    if ((nextTab === "image" || nextTab === "video") && file) {
      const expected = nextTab === "video" ? "video/" : "image/";
      if (!file.type.startsWith(expected)) {
        setFile(null);
      }
    }
  }

  function appendVoiceTranscript(transcript) {
    setText((current) => `${current}${current && !/\s$/.test(current) ? " " : ""}${transcript}`);
  }

  function selectMediaFile(chosen) {
    setError("");
    setResult(null);
    setReported(false);
    if (!chosen) {
      setFile(null);
      return;
    }
    if (tab === "image" && !chosen.type.startsWith("image/")) {
      setError(t.errInvalidImage);
      return;
    }
    if (tab === "video" && !chosen.type.startsWith("video/")) {
      setError(t.errInvalidVideo);
      return;
    }
    if (chosen.size > 25 * 1024 * 1024) {
      setError(t.errFileTooLarge);
      return;
    }
    setFile(chosen);
  }

  async function check() {
    setError("");
    setResult(null);
    setReported(false);
    setLoading(true);
    try {
      let res;
      if (tab === "image" || tab === "video") {
        if (!file) throw new Error(tab === "video" ? t.errNoVideo : t.errNoImage);
        const form = new FormData();
        form.append("file", file);
        form.append("caption", caption.trim());
        res = await apiFetch("/check-media", { method: "POST", body: form });
      } else if (tab === "link") {
        const cleanUrl = urlInput.trim();
        if (!cleanUrl.startsWith("http://") && !cleanUrl.startsWith("https://")) {
          throw new Error(t.errInvalidUrl);
        }
        res = await apiFetch("/check-url", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ url: cleanUrl, lang: uiLang }),
        });
      } else {
        if (text.trim().length < 10) {
          throw new Error(t.errMinText);
        }
        res = await apiFetch("/check-text", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: text.trim(), lang: uiLang }),
        });
      }
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || t.errBackend);
      setResult(data);
    } catch (e) {
      setError(e.message || t.errBackend);
    } finally {
      setLoading(false);
    }
  }

  async function report() {
    if (!result || reporting || reported) return;
    setReporting(true);
    try {
      const content =
        tab === "image" || tab === "video"
          ? `[${tab === "video" ? "Video" : "Image"}: ${file?.name || "upload"}] ${caption}`.trim()
          : tab === "link"
          ? `${result.title ? `${result.title} — ` : ""}${urlInput.trim()}`
          : text.trim();
      const res = await apiFetch("/report", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content, verdict: result.verdict }),
      });
      if (!res.ok) throw new Error(t.errReportFailed);
      setReported(true);
    } catch (e) {
      setError(e.message || t.errReportFailed);
    } finally {
      setReporting(false);
    }
  }

  const canSubmit =
    !loading &&
    (tab === "text"
      ? text.trim().length >= 10
      : tab === "image" || tab === "video"
      ? Boolean(file)
      : urlInput.trim().length >= 8);

  const buttonLabel = loading
    ? tab === "image"
      ? t.loadingImage
      : tab === "video"
      ? t.loadingVideo
      : tab === "link"
      ? t.loadingLink
      : t.loadingText
    : tab === "image"
    ? t.btnCheckImage
    : tab === "video"
    ? t.btnCheckVideo
    : tab === "link"
    ? t.btnCheckLink
    : t.btnCheckText;

  return (
    <main className="wrap">
      <Header
        t={t}
        uiLang={uiLang}
        onChangeLang={setUiLang}
        page={page}
        onChangePage={setPage}
        user={user}
        onLogout={handleLogout}
      />

      {authNotice && <div className="error-box" role="status">{authNotice}</div>}

      {page === "login" || page === "register" ? (
        <AuthPage
          mode={page}
          apiBase={API}
          t={t}
          onModeChange={setPage}
          onAuthenticated={handleAuthenticated}
        />
      ) : page === "history" ? (
        <HistoryPage apiBase={API} token={authToken} t={t} onAuthExpired={handleAuthExpired} />
      ) : page === "profile" ? (
        <ProfilePage
          apiBase={API}
          token={authToken}
          user={user}
          t={t}
          onAuthExpired={handleAuthExpired}
          onUserUpdated={setUser}
          onAccountDeleted={() => {
            handleLogout();
            setAuthNotice(t.accountDeleted);
          }}
        />
      ) : page === "reports" ? (
        <ReportsPage apiBase={API} t={t} />
      ) : (
        <>
          <CheckTabs t={t} tab={tab} onSelectTab={handleTabChange} />

          {tab === "text" && (
            <section
              className="panel"
              id="panel-text"
              role="tabpanel"
              aria-labelledby="tab-text"
            >
              <label className="field-label" htmlFor="claim-input">
                {t.textLabel}
              </label>
              <div className="voice-input-row">
                <textarea
                  id="claim-input"
                  rows={6}
                  placeholder={t.textPlaceholder}
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                />
                <VoiceInput uiLang={uiLang} t={t} onTranscript={appendVoiceTranscript} />
              </div>
              <div className="field-hint">
                <span>
                  {text.trim().length} {t.charsCount}
                </span>
                <span>{t.minChars}</span>
              </div>
            </section>
          )}

          {(tab === "image" || tab === "video") && (
            <MediaUploadPanel
              t={t}
              kind={tab}
              file={file}
              previewUrl={previewUrl}
              mediaMeta={mediaMeta}
              onMediaMeta={setMediaMeta}
              onSelectFile={selectMediaFile}
              caption={caption}
              onChangeCaption={setCaption}
            />
          )}

          {tab === "link" && (
            <section
              className="panel"
              id="panel-link"
              role="tabpanel"
              aria-labelledby="tab-link"
            >
              <label className="field-label" htmlFor="url-input">
                {t.linkLabel}
              </label>
              <input
                id="url-input"
                type="url"
                className="text-input"
                placeholder={t.linkPlaceholder}
                value={urlInput}
                onChange={(e) => setUrlInput(e.target.value)}
              />
              <p className="field-hint">
                <span>{t.linkHint}</span>
              </p>
            </section>
          )}

          <button type="button" className="primary-btn" onClick={check} disabled={!canSubmit}>
            {loading ? (
              <span className="loading-inline">
                <span className="spinner" aria-hidden="true" />
                {buttonLabel}
              </span>
            ) : (
              buttonLabel
            )}
          </button>

          {error && (
            <div className="error-box" role="alert">
              {error}
            </div>
          )}

          <ResultCard
            result={result}
            t={t}
            uiLang={uiLang}
            onReport={report}
            reporting={reporting}
            reported={reported}
            apiBase={API}
            token={authToken}
            checkType={tab}
            claimText={
              tab === "text"
                ? text.trim()
                : tab === "link"
                ? result?.title || urlInput.trim()
                : caption.trim()
            }
          />
        </>
      )}
    </main>
  );
}

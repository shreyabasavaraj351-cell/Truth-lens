import { UI_LANGUAGES } from "../i18n";

export default function Header({ t, uiLang, onChangeLang, page, onChangePage, user, onLogout }) {
  return (
    <header className="hero">
      <div className="hero-top">
        <div>
          <h1>{t.appName}</h1>
          <p className="sub">{t.subtitle}</p>
        </div>

        <div className="header-controls">
          <nav className="page-nav" aria-label="Main navigation">
            <button
              type="button"
              className={`nav-btn ${page === "check" ? "active" : ""}`}
              aria-current={page === "check" ? "page" : undefined}
              onClick={() => onChangePage("check")}
            >
              {t.navCheck}
            </button>
            <button
              type="button"
              className={`nav-btn ${page === "reports" ? "active" : ""}`}
              aria-current={page === "reports" ? "page" : undefined}
              onClick={() => onChangePage("reports")}
            >
              {t.navReports}
            </button>
            {user ? (
              <>
                <button
                  type="button"
                  className={`nav-btn ${page === "history" ? "active" : ""}`}
                  aria-current={page === "history" ? "page" : undefined}
                  onClick={() => onChangePage("history")}
                >
                  {t.navHistory}
                </button>
                <button
                  type="button"
                  className={`nav-btn ${page === "profile" ? "active" : ""}`}
                  aria-current={page === "profile" ? "page" : undefined}
                  onClick={() => onChangePage("profile")}
                >
                  {t.navProfile}
                </button>
                <button type="button" className="nav-btn" onClick={onLogout}>
                  {t.navLogout}
                </button>
              </>
            ) : (
              <>
                <button
                  type="button"
                  className={`nav-btn ${page === "login" ? "active" : ""}`}
                  aria-current={page === "login" ? "page" : undefined}
                  onClick={() => onChangePage("login")}
                >
                  {t.navLogin}
                </button>
                <button
                  type="button"
                  className={`nav-btn ${page === "register" ? "active" : ""}`}
                  aria-current={page === "register" ? "page" : undefined}
                  onClick={() => onChangePage("register")}
                >
                  {t.navRegister}
                </button>
              </>
            )}
          </nav>

          <div className="lang-switcher" role="group" aria-label={t.langLabel}>
            {UI_LANGUAGES.map((l) => (
              <button
                key={l.code}
                type="button"
                className={`lang-btn ${uiLang === l.code ? "active" : ""}`}
                aria-pressed={uiLang === l.code}
                onClick={() => onChangeLang(l.code)}
              >
                {l.label}
              </button>
            ))}
          </div>
        </div>
      </div>
    </header>
  );
}

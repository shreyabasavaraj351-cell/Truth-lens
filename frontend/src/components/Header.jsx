import { UI_LANGUAGES } from "../i18n";

export default function Header({ t, uiLang, onChangeLang, page, onChangePage }) {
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

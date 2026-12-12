import { useState } from "react";

export default function AuthPage({ mode, apiBase, t, onModeChange, onAuthenticated }) {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const isRegister = mode === "register";

  async function submit(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const response = await fetch(`${apiBase}/auth/${isRegister ? "register" : "login"}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, email, password }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || t.authRequestFailed);
      await onAuthenticated(data);
    } catch (err) {
      setError(err.message || t.authRequestFailed);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card account-panel" aria-labelledby="auth-heading">
      <h2 id="auth-heading">{isRegister ? t.registerTitle : t.loginTitle}</h2>
      <form className="account-form" onSubmit={submit}>
        {isRegister && (
          <label className="field-label" htmlFor="auth-name">
            {t.nameLabel}
            <input
              id="auth-name"
              className="text-input"
              autoComplete="name"
              maxLength={100}
              required
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
          </label>
        )}
        <label className="field-label" htmlFor="auth-email">
          {t.emailLabel}
          <input
            id="auth-email"
            className="text-input"
            type="email"
            autoComplete="email"
            maxLength={254}
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </label>
        <label className="field-label" htmlFor="auth-password">
          {t.passwordLabel}
          <input
            id="auth-password"
            className="text-input"
            type="password"
            autoComplete={isRegister ? "new-password" : "current-password"}
            minLength={isRegister ? 8 : undefined}
            maxLength={128}
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </label>
        {error && <div className="error-box" role="alert">{error}</div>}
        <button type="submit" className="primary-btn" disabled={busy}>
          {busy ? t.authSubmitting : isRegister ? t.registerButton : t.loginButton}
        </button>
      </form>
      <button
        type="button"
        className="ghost"
        onClick={() => onModeChange(isRegister ? "login" : "register")}
      >
        {isRegister ? t.haveAccount : t.needAccount}
      </button>
    </section>
  );
}

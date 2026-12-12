import { useState } from "react";

export default function ProfilePage({
  apiBase,
  token,
  user,
  t,
  onAuthExpired,
  onUserUpdated,
  onAccountDeleted,
}) {
  const [name, setName] = useState(user?.name || "");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [deletePassword, setDeletePassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function request(path, method, payload) {
    const response = await fetch(`${apiBase}${path}`, {
      method,
      headers: {
        Authorization: `Bearer ${token}`,
        ...(payload ? { "Content-Type": "application/json" } : {}),
      },
      ...(payload ? { body: JSON.stringify(payload) } : {}),
    });
    if (response.status === 401) {
      onAuthExpired();
      throw new Error(t.sessionExpired);
    }
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || t.profileRequestFailed);
    return data;
  }

  async function submit(event, action) {
    event.preventDefault();
    setError("");
    setMessage("");
    setBusy(true);
    try {
      const data = await action();
      if (data?.name) {
        onUserUpdated(data);
        setName(data.name);
      }
      setMessage(t.profileUpdated);
    } catch (err) {
      setError(err.message || t.profileRequestFailed);
    } finally {
      setBusy(false);
    }
  }

  async function deleteAccount(event) {
    event.preventDefault();
    if (!window.confirm(t.confirmDeleteAccount)) return;
    setError("");
    setMessage("");
    setBusy(true);
    try {
      await request("/auth/me", "DELETE", { password: deletePassword });
      onAccountDeleted();
    } catch (err) {
      setError(err.message || t.profileRequestFailed);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="account-panel">
      <div className="account-heading">
        <div>
          <h2>{t.profileTitle}</h2>
          <p className="muted-msg">{user?.email}</p>
        </div>
      </div>
      {message && <div className="success-box" role="status">{message}</div>}
      {error && <div className="error-box" role="alert">{error}</div>}

      <form className="card account-form" onSubmit={(event) => submit(event, () => request("/auth/me", "PUT", { name }))}>
        <h3>{t.profileNameHeading}</h3>
        <label className="field-label" htmlFor="profile-name">{t.nameLabel}</label>
        <input id="profile-name" className="text-input" maxLength={100} required value={name} onChange={(event) => setName(event.target.value)} />
        <button type="submit" className="primary-btn" disabled={busy}>{t.saveProfile}</button>
      </form>

      <form className="card account-form" onSubmit={(event) => submit(event, () => request("/auth/change-password", "POST", { current_password: currentPassword, new_password: newPassword }))}>
        <h3>{t.changePasswordTitle}</h3>
        <label className="field-label" htmlFor="current-password">{t.currentPasswordLabel}</label>
        <input id="current-password" className="text-input" type="password" autoComplete="current-password" required value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} />
        <label className="field-label" htmlFor="new-password">{t.newPasswordLabel}</label>
        <input id="new-password" className="text-input" type="password" autoComplete="new-password" minLength={8} required value={newPassword} onChange={(event) => setNewPassword(event.target.value)} />
        <button type="submit" className="primary-btn" disabled={busy}>{t.changePasswordButton}</button>
      </form>

      <form className="card account-form danger-panel" onSubmit={deleteAccount}>
        <h3>{t.deleteAccountTitle}</h3>
        <p className="muted-msg">{t.deleteAccountHint}</p>
        <label className="field-label" htmlFor="delete-password">{t.confirmPasswordLabel}</label>
        <input id="delete-password" className="text-input" type="password" autoComplete="current-password" required value={deletePassword} onChange={(event) => setDeletePassword(event.target.value)} />
        <button type="submit" className="danger-btn" disabled={busy}>{t.deleteAccountButton}</button>
      </form>
    </section>
  );
}

import { useEffect, useMemo, useState } from "react";

const API = "/api";
const DRIVETEST_BOOKING_URL = "https://booking.drivetest.ca/";
export const dateLabel = (iso, options = { year: "numeric", month: "long", day: "numeric" }) => {
  if (!iso) return "Not set";
  return new Intl.DateTimeFormat("en-CA", { ...options, timeZone: "UTC" }).format(new Date(`${iso}T12:00:00Z`));
};

const icons = {
  overview: <><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/></>,
  history: <><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5M12 7v5l3 2"/></>,
  settings: <><circle cx="12" cy="12" r="3"/><path d="m19.4 15 .1.1a1.8 1.8 0 0 1-2.5 2.5l-.1-.1a1.8 1.8 0 0 0-3 .9v.2a1.8 1.8 0 0 1-3.6 0v-.2a1.8 1.8 0 0 0-3-.9l-.1.1a1.8 1.8 0 1 1-2.5-2.5l.1-.1a1.8 1.8 0 0 0-.9-3h-.2a1.8 1.8 0 0 1 0-3.6h.2a1.8 1.8 0 0 0 .9-3l-.1-.1a1.8 1.8 0 1 1 2.5-2.5l.1.1a1.8 1.8 0 0 0 3-.9v-.2a1.8 1.8 0 0 1 3.6 0v.2a1.8 1.8 0 0 0 3 .9l.1-.1a1.8 1.8 0 1 1 2.5 2.5l-.1.1a1.8 1.8 0 0 0 .9 3h.2a1.8 1.8 0 0 1 0 3.6h-.2a1.8 1.8 0 0 0-.9 3Z"/></>,
  process: <><path d="M4 5h16v12H8l-4 3V5Z"/><path d="M8 9h8m-8 4h5"/></>,
  refresh: <><path d="M20 7v5h-5M4 17v-5h5"/><path d="M5.5 9A7 7 0 0 1 18 6l2 1M4 17l2-1a7 7 0 0 0 12.5-3"/></>,
  download: <><path d="M12 3v12m-5-5 5 5 5-5"/><path d="M5 17v3h14v-3"/></>,
  pin: <><path d="M20 10c0 5-8 11-8 11S4 15 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/></>,
  calendar: <><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/></>,
  mail: <><rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3 7 9 6 9-6"/></>,
  close: <><path d="m18 6-12 12M6 6l12 12"/></>,
  check: <><path d="m5 12 4 4L19 6"/></>,
  arrow: <><path d="M5 12h14m-6-6 6 6-6 6"/></>,
};
export function Icon({ name, size = 18 }) {
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">{icons[name]}</svg>;
}

export async function api(path, options = {}) {
  const response = await fetch(`${API}${path}`, {
    credentials: "same-origin",
    ...options,
    headers: { ...(options.body ? { "Content-Type": "application/json" } : {}), ...options.headers },
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.error || "The request could not be completed.");
  return payload;
}

export function StatCard({ label, value, foot, icon, accent = false, action }) {
  return <article className={`stat-card ${accent ? "stat-card-accent" : ""}`}><div className="stat-label">{label}<span className="stat-icon"><Icon name={icon}/></span></div><strong className="stat-value">{value}</strong><span className="stat-foot">{foot}</span>{action && <a className="stat-action" href={action.href} target="_blank" rel="noopener noreferrer">{action.label}<span aria-hidden="true">↗</span></a>}</article>;
}

export function SelectedLocations({ locations }) {
  return <div className="selected-locations" aria-live="polite">
    <strong>{locations.length ? `Selected centres (${locations.length})` : "No centres selected"}</strong>
    {locations.length ? <div className="selected-location-list">{locations.map((location) => <span className="selected-location-chip" key={location}>{location}</span>)}</div> : <span className="selected-location-empty">Choose at least one centre.</span>}
  </div>;
}

export function AlertTable({ rows, onPreview }) {
  const showType = new Set(rows.map((row) => row.testType).filter(Boolean)).size > 1;
  const showFoundDate = rows.some((row) => row.foundAt);
  const columnCount = 3 + Number(showType) + Number(showFoundDate);
  return <div className="table-scroll"><table className="alert-table"><thead><tr><th>TEST DATE</th>{showFoundDate && <th>FOUND DATE</th>}<th>TEST CENTRE</th>{showType && <th>TYPE</th>}<th aria-label="Actions"></th></tr></thead><tbody>
    {rows.length ? rows.map((row) => <tr key={row.id}>
      <td><strong>{dateLabel(row.date)}</strong></td>
      {showFoundDate && <td>{row.foundAt ? dateLabel(row.foundAt.slice(0, 10), { month: "short", day: "numeric", year: "numeric" }) : "—"}</td>}
      <td><span className="centre-name"><span className="centre-dot"><Icon name="pin" size={14}/></span>{row.location}</span></td>
      {showType && <td><span className="license-tag">{row.testType}</span></td>}
      <td><button className="row-link" onClick={() => onPreview(row)}>View alert</button></td>
    </tr>) : <tr><td colSpan={columnCount} className="empty-table">No matching appointments in your alert history yet. Run a scan to check availability.</td></tr>}
  </tbody></table></div>;
}

export function AuthPage({ config, onAuth }) {
  const [resetToken] = useState(() => new URLSearchParams(window.location.hash.split("?")[1] || "").get("token") || "");
  const [mode, setMode] = useState(() => window.location.hash.startsWith("#reset-password") ? "reset" : "register");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [locationSearch, setLocationSearch] = useState("");
  const defaults = config?.defaults || {};
  const locations = config?.availableLocations || [];
  const [form, setForm] = useState({
    name: defaults.name || "", email: "", password: "", confirmPassword: "", bookedDate: defaults.bookedDate || "",
    locations: defaults.locations || [], licenseTypes: defaults.licenseTypes || ["G"], emailAlerts: true,
  });
  const filteredLocations = locations.filter((location) => location.toLowerCase().includes(locationSearch.toLowerCase()));

  function update(key, value) { setForm((old) => ({ ...old, [key]: value })); }
  function toggleList(key, value) {
    setForm((old) => ({ ...old, [key]: old[key].includes(value) ? old[key].filter((item) => item !== value) : [...old[key], value] }));
  }

  async function submit(event) {
    event.preventDefault();
    setBusy(true); setError(""); setMessage("");
    try {
      if (mode === "request-reset") {
        const result = await api("/auth/password-reset/request", { method: "POST", body: JSON.stringify({ email: form.email }) });
        setMessage(result.message);
      } else if (mode === "reset") {
        if (form.password !== form.confirmPassword) throw new Error("The passwords do not match.");
        await api("/auth/password-reset/complete", { method: "POST", body: JSON.stringify({ token: resetToken, password: form.password }) });
        window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}`);
        setForm((old) => ({ ...old, password: "", confirmPassword: "" }));
        setMode("login");
        setMessage("Your password has been reset. Sign in with your new password.");
      } else {
        if (mode === "register" && form.password !== form.confirmPassword) throw new Error("The passwords do not match.");
        const payload = mode === "register" ? form : { email: form.email, password: form.password };
        const result = await api(`/auth/${mode}`, { method: "POST", body: JSON.stringify(payload) });
        onAuth(result.user);
      }
    } catch (requestError) { setError(requestError.message); }
    finally { setBusy(false); }
  }

  return <main className="auth-page"><section className="auth-intro"><a className="auth-brand" href="#home"><span className="brand-mark"><Icon name="check" size={22}/></span><span><strong>ROAD TEST ALERT</strong><small>ONTARIO</small></span></a><div className="auth-message"><p className="eyebrow">EARLIER APPOINTMENTS, LESS WAITING</p><h1>Keep an eye out<br/>for a sooner test.</h1><p>Set your test preferences. We’ll check for earlier dates and email you when one matches.</p><div className="auth-points"><span><Icon name="check" size={15}/> Your centres and test type</span><span><Icon name="check" size={15}/> Automatic email alerts for new matches</span><span><Icon name="check" size={15}/> You stay in control of rebooking</span></div></div><span className="auth-footer">ROAD TEST ALERT · ONTARIO</span></section>
    <section className="auth-form-wrap"><form className="auth-form" onSubmit={submit}><div className="auth-mode-switch" role="group" aria-label="Choose account action"><button type="button" className={mode === "register" ? "active" : ""} aria-pressed={mode === "register"} onClick={() => { setError(""); setMessage(""); setMode("register"); }}>Register</button><button type="button" className={mode === "login" ? "active" : ""} aria-pressed={mode === "login"} onClick={() => { setError(""); setMessage(""); setMode("login"); }}>Log in</button></div><div className="auth-form-heading"><p className="eyebrow">YOUR ROAD TEST ACCOUNT</p><h2>{mode === "register" ? "Create your account" : mode === "request-reset" ? "Reset your password" : mode === "reset" ? "Choose a new password" : "Welcome back"}</h2><p>{mode === "register" ? "Save your preferences and start checking for earlier openings." : mode === "request-reset" ? "Enter your account email and we’ll send a reset link if it matches an account." : mode === "reset" ? "Choose a new password for your account." : "Sign in to see your alert history and settings."}</p></div>
      {mode === "register" && <label className="form-field"><span>YOUR NAME</span><input value={form.name} onChange={(event) => update("name", event.target.value)} autoComplete="name" maxLength="80" required/></label>}
      {mode !== "reset" && <label className="form-field"><span>EMAIL ADDRESS</span><input type="email" value={form.email} onChange={(event) => update("email", event.target.value)} autoComplete="email" maxLength="254" required/></label>}
      {(mode === "register" || mode === "login" || mode === "reset") && <label className="form-field"><span>{mode === "reset" ? "NEW PASSWORD" : "PASSWORD"}</span><input aria-label={mode === "reset" ? "New password" : "Password"} type="password" value={form.password} onChange={(event) => update("password", event.target.value)} autoComplete={mode === "login" ? "current-password" : "new-password"} minLength={mode === "login" ? 1 : 8} maxLength="256" required/><small>{mode === "login" ? "Enter your account password." : "Use at least 8 characters."}</small></label>}
      {(mode === "register" || mode === "reset") && <label className="form-field"><span>{mode === "reset" ? "CONFIRM NEW PASSWORD" : "CONFIRM PASSWORD"}</span><input aria-label={mode === "reset" ? "Confirm new password" : "Confirm password"} type="password" value={form.confirmPassword} onChange={(event) => update("confirmPassword", event.target.value)} autoComplete="new-password" minLength="8" maxLength="256" required/></label>}
      {mode === "register" && <>
        <label className="form-field"><span>BOOKED TEST DATE</span><input type="date" value={form.bookedDate} onChange={(event) => update("bookedDate", event.target.value)} required/></label>
        <fieldset className="choice-group"><legend>ROAD TEST TYPE</legend>{["G", "G2"].map((type) => <label key={type} className="check-option"><input type="checkbox" checked={form.licenseTypes.includes(type)} onChange={() => toggleList("licenseTypes", type)}/><span>{type}</span></label>)}</fieldset>
        <fieldset className="location-fieldset"><legend>TEST CENTRES</legend><div className="location-search-wrap"><input className="location-search" value={locationSearch} onChange={(event) => setLocationSearch(event.target.value)} placeholder="Find a centre" aria-label="Find a test centre"/>{locationSearch && <button className="location-search-clear" type="button" onClick={() => setLocationSearch("")} aria-label="Clear test centre search">×</button>}</div><div className="location-options">{filteredLocations.map((location) => <label key={location} className="check-option"><input type="checkbox" checked={form.locations.includes(location)} onChange={() => toggleList("locations", location)}/><span>{location}</span></label>)}</div><SelectedLocations locations={form.locations}/></fieldset>
        <div className={`email-required-note ${config?.emailConfigured ? "ready" : "needs-setup"}`}><span className="email-required-icon"><Icon name="mail" size={17}/></span><span><strong>Automatic email alerts</strong><small>{config?.emailConfigured ? "Confirm your email address from the link we send to enable alerts." : "Email delivery needs to be configured on the server before alerts can be sent."}</small></span></div>
      </>}
      {error && <div className="form-error" role="alert">{error}</div>}{message && <div className="form-success" role="status">{message}</div>}
      {!config && <div className="form-error" role="alert">Connecting to the account service…</div>}
      <button className="primary-button auth-submit" disabled={busy || !config}>{busy ? "Please wait…" : mode === "register" ? "Create account" : mode === "login" ? "Sign in" : mode === "request-reset" ? "Send reset link" : "Reset password"}</button>
      {mode === "login" && <p className="auth-switch">Forgot your password? <button type="button" onClick={() => { setError(""); setMessage(""); setMode("request-reset"); }}>Reset it</button></p>}
      <p className="auth-switch">{mode === "register" ? "Already have an account?" : mode === "login" ? "New to Road Test Alert?" : "Remember your password?"} <button type="button" onClick={() => { setError(""); setMessage(""); setMode(mode === "register" || mode === "request-reset" || mode === "reset" ? "login" : "register"); }}> {mode === "register" ? "Sign in" : mode === "login" ? "Create an account" : "Sign in"}</button></p>
      <p className="auth-security">Your password is securely hashed on the server. Account settings are stored separately for each user.</p>
    </form></section></main>;
}

export function EmailPreview({ appointment, onClose, user }) {
  if (!appointment) return null;
  return <div className="modal-backdrop" role="presentation" onMouseDown={(event) => event.target === event.currentTarget && onClose()}><section className="email-modal" role="dialog" aria-modal="true" aria-labelledby="email-title">
    <div className="modal-top"><span className="email-label">APPOINTMENT ALERT</span><button className="icon-button" onClick={onClose} aria-label="Close alert"><Icon name="close"/></button></div><div className="mail-illustration"><Icon name="mail" size={23}/></div>
    <h2 id="email-title">An earlier {appointment.testType} test date is available</h2><p className="email-greeting">Hello {user.name}, an appointment matching your preferences was found. Check DriveTest for current availability before making any changes.</p>
    <div className="email-details"><div><span>TEST CENTRE</span><strong>{appointment.location}</strong></div><div><span>TEST TYPE</span><strong>{appointment.testType}</strong></div><div><span>AVAILABLE DATE</span><strong>{dateLabel(appointment.date)}</strong></div></div>
    <div className="email-notice">Use the official DriveTest booking service to review the opening and manage your appointment.</div><a className="primary-button email-booking-link" href={DRIVETEST_BOOKING_URL} target="_blank" rel="noopener noreferrer">Book or manage on DriveTest <span aria-hidden="true">↗</span></a><button className="secondary-button modal-done" onClick={onClose}>Close</button>
  </section></div>;
}

export function Overview({ user, notifications, onScan, onPreview, onHistory, scanning }) {
  const date = user.bookedDate;
  const lastScan = user.lastScanAt ? new Intl.DateTimeFormat("en-CA", { dateStyle: "medium", timeStyle: "short" }).format(new Date(user.lastScanAt)) : "Not scanned yet";
  return <>
    <div className="page-heading"><div><p className="eyebrow">OVERVIEW</p><h1>Welcome back, {user.name}<span className="sparkle">✳</span></h1><p className="heading-copy">We’ll check your selected centres for earlier dates.</p></div><div className="scan-action-group"><button className="primary-button" onClick={onScan} disabled={scanning}><Icon name="refresh"/>{scanning ? "Checking availability…" : "Check for earlier dates"}</button><span className="last-scan-note">Last scan: {lastScan}</span></div></div>
    <div className="stats-grid"><StatCard label="MATCHING ALERTS" value={notifications.length} foot="Saved for this account" icon="history" accent/><StatCard label="BOOKED ROAD TEST" value={dateLabel(date, { month: "short", day: "numeric", year: "numeric" })} foot={`${user.licenseTypes.join(" + ")} class · your cutoff date`} icon="calendar" action={{ href: DRIVETEST_BOOKING_URL, label: "Book or manage on DriveTest" }}/><StatCard label="SEARCH CENTRES" value={`${user.locations.length} ${user.locations.length === 1 ? "centre" : "centres"}`} foot={`${user.licenseTypes.join(" + ")} test · ${user.locations.join(" + ")}`} icon="pin"/></div>
    <section className="content-card"><div className="section-heading"><div><p className="eyebrow">YOUR ACCOUNT</p><h2>Recent alert history <span className="count-badge">{notifications.length}</span></h2><p>Openings found by your scans and saved to your account.</p></div><button className="quiet-button" onClick={onHistory}>View all alerts <Icon name="arrow" size={15}/></button></div><AlertTable rows={notifications.slice(0, 5)} onPreview={onPreview}/>{notifications.length > 5 && <div className="table-bottom-note">Showing the five most recent records.</div>}</section>
  </>;
}

export function History({ notifications, onPreview, filter, setFilter, search, setSearch, user }) {
  return <><div className="page-heading"><div><p className="eyebrow">ALERT HISTORY</p><h1>Notification history</h1><p className="heading-copy">Review matches found by your account’s scans.</p></div></div>
    <div className="history-toolbar"><label className="search-field"><span className="search-glyph">⌕</span><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search date or centre" aria-label="Search alert history"/></label><label className="select-wrap"><span>TEST CENTRE</span><select value={filter} onChange={(event) => setFilter(event.target.value)}><option value="all">All centres</option>{user.locations.map((location) => <option key={location}>{location}</option>)}</select></label><span className="results-count">{notifications.length} {notifications.length === 1 ? "record" : "records"}</span></div>
    <section className="content-card history-card"><div className="section-heading"><div><p className="eyebrow">ACCOUNT ACTIVITY</p><h2>Earlier appointment dates</h2><p>Each location, test type, and date is stored once for your account.</p></div><span className="history-total"><Icon name="check" size={15}/> Private to your account</span></div><AlertTable rows={notifications} onPreview={onPreview}/></section>
  </>;
}

export function ProfileEditor({ user, locations, onSave }) {
  const [form, setForm] = useState({ ...user, scanFrequencyMinutes: user.scanFrequencyMinutes ?? 120, currentPassword: "", newPassword: "", confirmPassword: "" });
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  useEffect(() => setForm((current) => ({ ...current, emailVerified: user.emailVerified })), [user.emailVerified]);
  function update(key, value) { setForm((old) => ({ ...old, [key]: value })); }
  function toggle(key, value) { setForm((old) => ({ ...old, [key]: old[key].includes(value) ? old[key].filter((item) => item !== value) : [...old[key], value] })); }
  async function submit(event) {
    event.preventDefault(); setBusy(true); setError(""); setMessage("");
    try {
      const emailChanged = form.email.trim().toLowerCase() !== user.email.toLowerCase();
      if ((emailChanged || form.newPassword) && !form.currentPassword) throw new Error("Enter your current password to change your email or password.");
      if (form.newPassword && form.newPassword !== form.confirmPassword) throw new Error("The new passwords do not match.");
      if (form.newPassword && (form.newPassword.length < 8 || form.newPassword.length > 256)) throw new Error("Use a new password between 8 and 256 characters.");
      const { confirmPassword, ...payload } = form;
      const result = await api("/profile", { method: "PUT", body: JSON.stringify(payload) });
      onSave(result.profile);
      setForm({ ...result.profile, currentPassword: "", newPassword: "", confirmPassword: "" });
      setMessage("Your account settings have been saved.");
    }
    catch (requestError) { setError(requestError.message); }
    finally { setBusy(false); }
  }
  return <form className="content-card settings-card" onSubmit={submit}><div className="section-heading"><div><p className="eyebrow">ACCOUNT SETTINGS</p><h2>Contact and test preferences</h2><p>Update the details and search filters used for your alerts.</p></div><button type="submit" className="primary-button" disabled={busy}>{busy ? "Saving…" : "Save account settings"}</button></div>
    {!form.emailVerified && <EmailVerificationNotice email={form.email}/>}
    <div className="profile-form-grid"><label className="form-field"><span>NAME</span><input value={form.name} maxLength="80" onChange={(event) => update("name", event.target.value)} required/></label><label className="form-field"><span>EMAIL ADDRESS</span><input type="email" value={form.email} onChange={(event) => update("email", event.target.value)} required/></label><label className="form-field"><span>BOOKED TEST DATE</span><input type="date" value={form.bookedDate} onChange={(event) => update("bookedDate", event.target.value)} required/></label>
    <label className="form-field"><span>AUTOMATIC CHECK FREQUENCY</span><select aria-label="Automatic check frequency" value={form.scanFrequencyMinutes} onChange={(event) => update("scanFrequencyMinutes", Number(event.target.value))}><option value={60}>Every hour</option><option value={120}>Every 2 hours</option><option value={360}>Every 6 hours</option><option value={720}>Every 12 hours</option><option value={1440}>Once a day</option></select><small>Manual checks stay available anytime.</small></label>
    <label className="settings-alert-preference"><input type="checkbox" checked={form.emailAlerts} onChange={(event) => update("emailAlerts", event.target.checked)}/><span><strong>Email notifications</strong><small>{form.emailAlerts ? "You’ll receive an email when a matching earlier date is found." : "Email notifications are paused. You can turn them back on anytime."}</small></span></label>
    <fieldset className="choice-group"><legend>ROAD TEST TYPE</legend>{["G", "G2"].map((type) => <label key={type} className="check-option"><input type="checkbox" checked={form.licenseTypes.includes(type)} onChange={() => toggle("licenseTypes", type)}/><span>{type}</span></label>)}</fieldset>
    <fieldset className="location-fieldset settings-locations"><legend>TEST CENTRES</legend><div className="location-options compact-locations">{locations.map((location) => <label key={location} className="check-option"><input type="checkbox" checked={form.locations.includes(location)} onChange={() => toggle("locations", location)}/><span>{location}</span></label>)}</div><SelectedLocations locations={form.locations}/></fieldset>
    <details className="account-password-fields"><summary><strong>Change password</strong><span>Leave the new password blank to keep your current password.</span></summary><div className="password-field-grid"><label className="form-field"><span>CURRENT PASSWORD</span><input aria-label="Current password" type="password" autoComplete="current-password" value={form.currentPassword} onChange={(event) => update("currentPassword", event.target.value)}/></label><label className="form-field"><span>NEW PASSWORD</span><input aria-label="New password" type="password" autoComplete="new-password" minLength="8" maxLength="256" value={form.newPassword} onChange={(event) => update("newPassword", event.target.value)}/></label><label className="form-field"><span>CONFIRM NEW PASSWORD</span><input aria-label="Confirm new password" type="password" autoComplete="new-password" minLength="8" maxLength="256" value={form.confirmPassword} onChange={(event) => update("confirmPassword", event.target.value)}/></label></div></details></div>
    {error && <div className="form-error" role="alert">{error}</div>}{message && <div className="form-success" role="status">{message}</div>}
    <div className="settings-actions"><span className="settings-hint">{form.emailAlerts ? "Email notifications are on." : "Email notifications are paused."}</span></div>
  </form>;
}

export function EmailVerificationNotice({ email }) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function resend() {
    setBusy(true); setMessage(""); setError("");
    try {
      const result = await api("/email-verification/request", { method: "POST", body: "{}" });
      setMessage(result.message);
    } catch (requestError) { setError(requestError.message); }
    finally { setBusy(false); }
  }

  return <div className="email-verification-note"><div><strong>Verify your email to receive automatic alerts</strong><small>We sent a confirmation link to {email}. Open it to finish verifying; this reminder disappears after verification. The link expires in 24 hours.</small>{error && <small className="verification-error" role="alert">{error}</small>}{message && <small className="verification-success" role="status">{message}</small>}</div><button type="button" className="quiet-button" onClick={resend} disabled={busy}>{busy ? "Sending…" : "Resend verification email"}</button></div>;
}

export function HowItWorks({ user }) {
  const steps = [["01", "Check available appointments", "Each scan checks the latest appointment table."], ["02", "Filter for an earlier test", `Keep ${user.licenseTypes.join(" / ")} tests at ${user.locations.join(" or ")} before ${dateLabel(user.bookedDate)}.`], ["03", "Save and email the match", "New matching dates are saved to your alert history and emailed to your account."]];
  return <><div className="page-heading"><div><p className="eyebrow">YOUR NOTIFICATION SERVICE</p><h1>How the alerts work</h1><p className="heading-copy">Filter. Compare. Notify. Every scan applies your saved date, centres, and test types.</p></div></div>{!user.emailVerified && <EmailVerificationNotice email={user.email}/>}<section className="content-card process-card"><div className="section-heading"><div><p className="eyebrow">FROM CHECK TO EMAIL</p><h2>Three steps</h2><p>The app applies your saved settings on every scan.</p></div></div><div className="process-list">{steps.map(([number, title, description]) => <article key={number}><span className="process-number">{number}</span><div><h3>{title}</h3><p>{description}</p></div><span className="process-complete"><Icon name="check" size={15}/></span></article>)}</div></section></>;
}

export function App() {
  const [config, setConfig] = useState(null);
  const [user, setUser] = useState(null);
  const [notifications, setNotifications] = useState([]);
  const [emailConfigured, setEmailConfigured] = useState(false);
  const [loading, setLoading] = useState(true);
  const [connectionError, setConnectionError] = useState("");
  const [view, setView] = useState("overview");
  const [locationFilter, setLocationFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [preview, setPreview] = useState(null);
  const [toast, setToast] = useState(null);
  const [emailVerificationNotice, setEmailVerificationNotice] = useState(null);
  const [scanning, setScanning] = useState(false);

  async function loadAccount(currentUser) {
    setView(currentUser.hasSeenIntro ? "overview" : "process");
    let accountUser = currentUser;
    if (!currentUser.hasSeenIntro) {
      try {
        const result = await api("/onboarding/complete", { method: "POST", body: "{}" });
        accountUser = result.user;
      } catch {
        // Keep showing the first-run guide if its viewed state could not be saved.
      }
    }
    setUser(accountUser);
    const [history, emailState] = await Promise.all([api("/notifications"), api("/email-status")]);
    setNotifications(history.notifications);
    setEmailConfigured(emailState.configured);
  }

  useEffect(() => {
    Promise.all([api("/config"), api("/me")]).then(async ([appConfig, me]) => {
      setConfig(appConfig);
      let currentUser = me.user;
      if (window.location.hash.startsWith("#verify-email")) {
        const token = new URLSearchParams(window.location.hash.split("?")[1] || "").get("token") || "";
        try {
          const result = await api("/auth/email-verification/complete", { method: "POST", body: JSON.stringify({ token }) });
          setEmailVerificationNotice({ success: true, message: "Your email is verified. Automatic alerts are now enabled." });
          if (currentUser?.id === result.user.id) currentUser = result.user;
          if (currentUser) setToast({ title: "Email verified", message: "Automatic alerts are now enabled." });
        } catch (error) {
          setEmailVerificationNotice({ success: false, message: error.message });
        }
        window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}`);
      }
      if (currentUser) await loadAccount(currentUser);
    }).catch((error) => setConnectionError(error.message || "Cannot connect to the account service."))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    async function completeVerificationFromHash() {
      if (!window.location.hash.startsWith("#verify-email")) return;
      const token = new URLSearchParams(window.location.hash.split("?")[1] || "").get("token") || "";
      try {
        const result = await api("/auth/email-verification/complete", { method: "POST", body: JSON.stringify({ token }) });
        setEmailVerificationNotice({ success: true, message: "Your email is verified. Automatic alerts are now enabled." });
        if (user?.id === result.user.id) setUser(result.user);
        if (user) setToast({ title: "Email verified", message: "Automatic alerts are now enabled." });
      } catch (error) {
        setEmailVerificationNotice({ success: false, message: error.message });
      }
      window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}`);
    }
    window.addEventListener("hashchange", completeVerificationFromHash);
    return () => window.removeEventListener("hashchange", completeVerificationFromHash);
  }, [user]);

  useEffect(() => {
    if (!user || user.emailVerified) return undefined;
    async function refreshVerificationStatus() {
      if (document.visibilityState !== "visible") return;
      try {
        const result = await api("/me");
        if (result.user?.id === user.id) setUser(result.user);
      } catch {
        // Keep the reminder visible if the account service is temporarily unavailable.
      }
    }
    window.addEventListener("focus", refreshVerificationStatus);
    document.addEventListener("visibilitychange", refreshVerificationStatus);
    return () => {
      window.removeEventListener("focus", refreshVerificationStatus);
      document.removeEventListener("visibilitychange", refreshVerificationStatus);
    };
  }, [user]);

  const filtered = useMemo(() => notifications.filter((item) => (locationFilter === "all" || item.location === locationFilter) && (!search.trim() || `${item.location} ${item.date} ${dateLabel(item.date)}`.toLowerCase().includes(search.trim().toLowerCase()))), [notifications, locationFilter, search]);

  function announce(title, message) {
    setToast({ title, message });
    window.clearTimeout(announce.timer);
    announce.timer = window.setTimeout(() => setToast(null), 6500);
  }

  async function signOut() {
    await api("/auth/logout", { method: "POST" }).catch(() => {});
    setUser(null); setNotifications([]); setView("overview"); setToast(null);
  }

  async function runScan() {
    setScanning(true); setToast(null);
    try {
      const result = await api("/scan", { method: "POST", body: "{}" });
      const history = await api("/notifications");
      const me = await api("/me");
      setNotifications(history.notifications);
      if (me.user) setUser(me.user);
      if (!result.new) announce("Scan complete", `${result.checked} openings checked · no new earlier matches found.`);
      else if (result.emailStatus === "sent") announce("Earlier dates found", `${result.new} new match${result.new === 1 ? "" : "es"} · email alert sent.`);
      else if (result.emailStatus === "failed") announce("Matches found, email failed", result.emailError || `${result.new} new match${result.new === 1 ? "" : "es"} saved. Check email setup.`);
      else announce("Earlier dates found", `${result.new} new match${result.new === 1 ? "" : "es"} saved to your account.`);
    } catch (error) { announce("Scan could not finish", error.message); }
    finally { setScanning(false); }
  }

  async function exportCsv() {
    const escape = (value) => `"${String(value).replaceAll('"', '""')}"`;
    const lines = [["date", "location", "test_type", "email_status"], ...filtered.map((item) => [item.date, item.location, item.testType, item.emailStatus])];
    const blob = new Blob([lines.map((row) => row.map(escape).join(",")).join("\r\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob); const anchor = document.createElement("a");
    anchor.href = url; anchor.download = "road-test-alert-history.csv"; anchor.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  if (loading) return <div className="loading-screen"><span className="loading-mark"><Icon name="refresh"/></span><p>Connecting to Road Test Alert…</p></div>;
  if (!user) return <>{emailVerificationNotice && <div className={emailVerificationNotice.success ? "form-success auth-verification-result" : "form-error auth-verification-result"} role={emailVerificationNotice.success ? "status" : "alert"}>{emailVerificationNotice.message}</div>}<AuthPage config={config} onAuth={(newUser) => loadAccount(newUser).catch((error) => setConnectionError(error.message))}/>{(connectionError || toast) && <div className="auth-error" role="alert">{connectionError || toast?.message}</div>}</>;
  const navItems = [["overview", "Overview", "overview"], ["history", "Alert history", "history"], ["settings", "Account", "settings"], ["process", "How it works", "process"]];

  return <div className="app-shell"><aside className="sidebar"><a className="brand" href="#overview" onClick={() => setView("overview")}><span className="brand-mark"><Icon name="check" size={22}/></span><span><strong>ROAD TEST ALERT</strong><small>ONTARIO</small></span></a><div className="sidebar-label">YOUR ACCOUNT</div><nav className="side-nav" aria-label="Main navigation">{navItems.map(([id, label, icon]) => <button key={id} className={`nav-item ${view === id ? "active" : ""}`} onClick={() => setView(id)}>{id !== "history" && <Icon name={icon}/>}<span>{label}</span></button>)}</nav></aside>
    <main className="main-panel"><header className="app-topbar"><div className="mobile-brand"><span className="brand-mark"><Icon name="check" size={20}/></span><strong>ROAD TEST ALERT</strong></div><div className="topbar-right">{!emailConfigured && <button type="button" className="topbar-email-status email-status-warning" onClick={() => setView("settings")} aria-label="Email setup needed. Open account settings" title="Email alerts are unavailable until server setup is complete"><span className="topbar-status-icon"><Icon name="mail" size={16}/></span><span className="topbar-email-copy"><strong>Email setup needed</strong><small>Email alerts unavailable</small></span><i className="email-warning-dot"/></button>}{emailConfigured && !user.emailVerified && view !== "process" && view !== "settings" && <button type="button" className="topbar-email-status email-status-warning" onClick={() => setView("settings")} aria-label="Email verification needed. Open account settings" title="Verify your account email to receive alerts"><span className="topbar-status-icon"><Icon name="mail" size={16}/></span><span className="topbar-email-copy"><strong>Verify your email</strong><small>Alerts start after verification</small></span><i className="email-warning-dot"/></button>}<div className={`topbar-account ${!emailConfigured || (!user.emailVerified && view !== "process" && view !== "settings") ? "has-email-warning" : ""}`}><span className="profile-avatar">{user.name[0].toUpperCase()}</span><span className="topbar-account-copy"><strong>{user.name}</strong><small>{user.email}</small></span><button className="topbar-signout" onClick={signOut}>Sign out</button></div></div></header>
      <div className="main-content">{view === "overview" && <Overview user={user} notifications={notifications} onScan={runScan} onPreview={setPreview} onHistory={() => setView("history")} scanning={scanning}/>}{view === "history" && <><div className="page-heading"><div><p className="eyebrow">ALERT HISTORY</p><h1>Notification history</h1><p className="heading-copy">Review matches found by your account’s scans.</p></div><button className="secondary-button" onClick={exportCsv}><Icon name="download"/>Download CSV</button></div><div className="history-toolbar"><label className="search-field"><span className="search-glyph">⌕</span><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search date or centre" aria-label="Search alert history"/></label><label className="select-wrap"><span>TEST CENTRE</span><select value={locationFilter} onChange={(event) => setLocationFilter(event.target.value)}><option value="all">All centres</option>{user.locations.map((location) => <option key={location}>{location}</option>)}</select></label><span className="results-count">{filtered.length} {filtered.length === 1 ? "record" : "records"}</span></div><section className="content-card history-card"><div className="section-heading"><div><p className="eyebrow">ACCOUNT ACTIVITY</p><h2>Earlier appointment dates</h2><p>Each location, test type, and date is stored once for your account.</p></div><span className="history-total"><Icon name="check" size={15}/> Private to your account</span></div><AlertTable rows={filtered} onPreview={setPreview}/></section></>}{view === "settings" && <><div className="page-heading"><div><p className="eyebrow">ACCOUNT SETTINGS</p><h1>Account</h1><p className="heading-copy">Manage your login details and road test preferences.</p></div></div><ProfileEditor user={user} locations={config.availableLocations} onSave={setUser}/></>}{view === "process" && <HowItWorks user={user}/>}</div>
      <footer className="app-footer"><span>ROAD TEST ALERT · ONTARIO</span><a href="https://github.com/imran1503/ontario-road-test-notifier" target="_blank" rel="noopener noreferrer">View source on GitHub <span aria-hidden="true">↗</span></a><span>Your profile and alert history are private to your account.</span></footer>
    </main>
    {toast && <div className="toast" role="status" aria-live="polite"><span className="toast-check"><Icon name="check" size={16}/></span><span><strong>{toast.title}</strong><small>{toast.message}</small></span><button onClick={() => setToast(null)} aria-label="Dismiss notification"><Icon name="close" size={15}/></button></div>}
    <EmailPreview appointment={preview} user={user} onClose={() => setPreview(null)}/>
  </div>;
}

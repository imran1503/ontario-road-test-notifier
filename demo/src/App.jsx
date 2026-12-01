import { useMemo, useState } from "react";
import { demoData } from "../sample-data.js";

const profile = demoData.profile;
const appointmentLabel = (iso, options = { year: "numeric", month: "long", day: "numeric" }) =>
  new Intl.DateTimeFormat("en-CA", { ...options, timeZone: "UTC" }).format(new Date(`${iso}T12:00:00Z`));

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

function Icon({ name, size = 18 }) {
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">{icons[name]}</svg>;
}

function StatCard({ label, value, foot, icon, accent = false }) {
  return <article className={`stat-card ${accent ? "stat-card-accent" : ""}`}><div className="stat-label">{label}<span className="stat-icon"><Icon name={icon}/></span></div><strong className="stat-value">{value}</strong><span className="stat-foot">{foot}</span></article>;
}

function AlertTable({ rows, onPreview, compact = false }) {
  return <div className="table-scroll"><table className="alert-table"><thead><tr><th>TEST DATE</th><th>TEST CENTRE</th><th>TYPE</th><th>HISTORY</th><th aria-label="Actions"></th></tr></thead><tbody>
    {rows.length ? rows.map((row) => <tr key={row.id}>
      <td><strong>{appointmentLabel(row.date)}</strong><span className="date-note">Earlier than {appointmentLabel(profile.bookedDate, { month: "short", day: "numeric" })}</span></td>
      <td><span className="centre-name"><span className="centre-dot"><Icon name="pin" size={14}/></span>{row.location}</span></td>
      <td><span className="license-tag">{row.type}</span></td>
      <td><span className="history-tag"><span/>Recorded</span></td>
      <td><button className="row-link" onClick={() => onPreview(row)}>Preview email</button></td>
    </tr>) : <tr><td colSpan="5" className="empty-table">No saved records match these filters.</td></tr>}
  </tbody></table>{compact && rows.length > 5 && <div className="table-bottom-note">Showing the latest 5 matching records.</div>}</div>;
}

function EmailPreview({ appointment, onClose }) {
  if (!appointment) return null;
  return <div className="modal-backdrop" role="presentation" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
    <section className="email-modal" role="dialog" aria-modal="true" aria-labelledby="email-title">
      <div className="modal-top"><span className="email-label">EMAIL PREVIEW · NOT SENT</span><button className="icon-button" onClick={onClose} aria-label="Close preview"><Icon name="close"/></button></div>
      <div className="mail-illustration"><Icon name="mail" size={23}/></div>
      <h2 id="email-title">An earlier G test date is available</h2>
      <p className="email-greeting">Hello {profile.name}, an earlier appointment was recorded in your notification history. Check the official booking site to confirm current availability.</p>
      <div className="email-details"><div><span>TEST CENTRE</span><strong>{appointment.location}</strong></div><div><span>TEST TYPE</span><strong>{appointment.type}</strong></div><div><span>AVAILABLE DATE</span><strong>{appointmentLabel(appointment.date)}</strong></div></div>
      <div className="email-notice">Local preview only. No email was sent, no booking was changed, and this date is historical sample data.</div>
      <button className="primary-button modal-done" onClick={onClose}>Done</button>
    </section>
  </div>;
}

function Overview({ rows, onPreview, onHistory, onReplay, filters }) {
  const recentRows = rows.slice(0, 5);
  return <>
    <div className="page-heading"><div><p className="eyebrow">YOUR SAVED PROFILE <span>/</span> OVERVIEW</p><h1>Welcome back, {profile.name}<span className="sparkle">✳</span></h1><p className="heading-copy">Your booked G test is <strong>{appointmentLabel(profile.bookedDate)}</strong>. Here’s what the notifier has recorded.</p></div><button className="primary-button" onClick={onReplay}><Icon name="refresh"/>Replay saved scan</button></div>
    <div className="status-banner"><span className="status-indicator"/><strong>Local history loaded</strong><span className="status-separator"/><span>Snapshot <b>{appointmentLabel(demoData.snapshotDate)}</b></span><span className="banner-spacer"/><span className="source-label"><i/> From your saved files</span></div>
    <div className="stats-grid"><StatCard label="RECORDED ALERTS" value={demoData.notifications.length} foot="Earlier test dates in saved history" icon="history" accent/><StatCard label="BOOKED ROAD TEST" value={appointmentLabel(profile.bookedDate, { month: "short", day: "numeric" })} foot="G class · saved cutoff date" icon="calendar"/><StatCard label="YOUR SEARCH FILTERS" value={`${profile.locations.length} centres`} foot={`${profile.licenseTypes.join(" + ")} test · ${profile.locations.join(" + ")}`} icon="pin"/></div>
    <section className="content-card"><div className="section-heading"><div><p className="eyebrow">FROM YOUR REPOSITORY</p><h2>Recent alert history <span className="count-badge">{rows.length}</span></h2><p>Earlier test dates recorded for your saved filters.</p></div><button className="quiet-button" onClick={onHistory}>View all alerts <Icon name="arrow" size={15}/></button></div><AlertTable rows={recentRows} onPreview={onPreview} compact/></section>
    <section className="flow-card"><div className="flow-heading"><span className="flow-icon"><Icon name="process"/></span><div><p className="eyebrow">HOW THE AUTOMATION WORKS</p><h2>Filter. Compare. Notify once.</h2></div></div><div className="flow-steps"><div><b>01</b><span>Check available<br/>appointments</span></div><i/><div><b>02</b><span>Compare with booked<br/>test date</span></div><i/><div><b>03</b><span>Skip saved alerts<br/>and notify once</span></div></div></section>
    <p className="scope-note">This page uses a local snapshot of your saved settings and notification history. It does not show current DriveTest availability.</p>
  </>;
}

function History({ rows, onPreview, filter, setFilter, search, setSearch, onExport }) {
  return <>
    <div className="page-heading"><div><p className="eyebrow">YOUR SAVED PROFILE <span>/</span> ALERT HISTORY</p><h1>Notification history</h1><p className="heading-copy">These records come from <strong>{demoData.sourceFile}</strong> and are shown in chronological order.</p></div><button className="secondary-button" onClick={onExport}><Icon name="download"/>Download CSV</button></div>
    <div className="history-toolbar"><label className="search-field"><span className="search-glyph">⌕</span><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search date or centre" aria-label="Search alert history"/></label><label className="select-wrap"><span>TEST CENTRE</span><select value={filter} onChange={(event) => setFilter(event.target.value)}><option value="all">All centres</option>{profile.locations.map((location) => <option key={location}>{location}</option>)}</select></label><span className="results-count">{rows.length} {rows.length === 1 ? "record" : "records"}</span></div>
    <section className="content-card history-card"><div className="section-heading"><div><p className="eyebrow">SAVED ALERT IDS</p><h2>Earlier appointment dates</h2><p>Entries are deduplicated by centre, test type, and date.</p></div><span className="history-total"><Icon name="check" size={15}/> Saved snapshot</span></div><AlertTable rows={rows} onPreview={onPreview}/><div className="card-footnote">The source file stores alert IDs, not delivery timestamps. “Recorded” means the appointment key is present in that file.</div></section>
  </>;
}

function Settings() {
  return <>
    <div className="page-heading"><div><p className="eyebrow">YOUR SAVED PROFILE <span>/</span> PREFERENCES</p><h1>Search preferences</h1><p className="heading-copy">These settings are read from <strong>check_dates.py</strong> for this presentation snapshot.</p></div></div>
    <section className="content-card settings-card"><div className="section-heading"><div><p className="eyebrow">MATCHING RULES</p><h2>What the notifier looks for</h2><p>These are read-only values from the existing script.</p></div><span className="read-only-badge">READ ONLY</span></div><div className="preference-grid"><article><span className="preference-icon"><Icon name="overview"/></span><div><span>PROFILE NAME</span><strong>{profile.name}</strong></div></article><article><span className="preference-icon"><Icon name="calendar"/></span><div><span>BOOKED TEST DATE</span><strong>{appointmentLabel(profile.bookedDate)}</strong></div></article><article><span className="preference-icon"><Icon name="pin"/></span><div><span>TEST CENTRES</span><strong>{profile.locations.join(", ")}</strong></div></article><article><span className="preference-icon"><Icon name="history"/></span><div><span>LICENCE TYPES</span><strong>{profile.licenseTypes.join(", ")}</strong></div></article></div><p className="settings-warning">The app is a presentation demo. It does not write back to your Python configuration or change how the GitHub Action runs.</p></section>
    <section className="content-card flow-detail-card"><div className="section-heading"><div><p className="eyebrow">CURRENT DEDUPLICATION KEY</p><h2>One alert per unique opening</h2><p>The existing script builds a key from these three values:</p></div></div><div className="key-example"><code>location</code><span>+</span><code>test type</code><span>+</span><code>available date</code></div></section>
  </>;
}

function HowItWorks() {
  const steps = [
    ["01", "Fetch the availability feed", "A GitHub Actions run requests the public bookable dates data."],
    ["02", "Apply your saved preferences", "Only Barrie or Orillia dates for your G test are kept."],
    ["03", "Compare with the booked test", "A date after October 20, 2026 is outside this profile’s target window."],
    ["04", "Remember and notify once", "The location, test type, and date key is saved to prevent repeating the same alert."],
  ];
  return <>
    <div className="page-heading"><div><p className="eyebrow">A CLEAR LOOK AT THE PROCESS</p><h1>How the alert works</h1><p className="heading-copy">A small automation that helps a learner notice an earlier opening.</p></div></div>
    <section className="content-card process-card"><div className="section-heading"><div><p className="eyebrow">FROM CHECK TO EMAIL</p><h2>Four simple steps</h2><p>The flow shown here follows the current repository implementation.</p></div><span className="read-only-badge">CONCEPT WALKTHROUGH</span></div><div className="process-list">{steps.map(([number, title, description]) => <article key={number}><span className="process-number">{number}</span><div><h3>{title}</h3><p>{description}</p></div><span className="process-complete"><Icon name="check" size={15}/></span></article>)}</div><div className="process-disclaimer">The live checker and email sender remain in the existing Python and GitHub Actions workflow. This React app reads a local data snapshot for demonstration.</div></section>
  </>;
}

export function App() {
  const [view, setView] = useState("overview");
  const [filter, setFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [preview, setPreview] = useState(null);
  const [toast, setToast] = useState(null);
  const matched = useMemo(() => demoData.notifications
    .map((item) => ({ ...item, id: `${item.location}|${item.type}|${item.date}` }))
    .filter((item) => filter === "all" || item.location === filter)
    .filter((item) => {
      const query = search.trim().toLowerCase();
      return !query || item.location.toLowerCase().includes(query) || item.date.includes(query) || appointmentLabel(item.date).toLowerCase().includes(query);
    })
    .sort((a, b) => a.date.localeCompare(b.date)), [filter, search]);

  function announce(title, message) {
    setToast({ title, message });
    window.clearTimeout(announce.timer);
    announce.timer = window.setTimeout(() => setToast(null), 6000);
  }

  function replayScan() {
    const matching = demoData.notifications.filter((item) => profile.locations.includes(item.location) && profile.licenseTypes.includes(item.type) && item.date <= profile.bookedDate);
    const remembered = new Set(demoData.notifications.map((item) => `${item.location}|${item.type}|${item.date}`));
    const duplicateCount = matching.filter((item) => remembered.has(`${item.location}|${item.type}|${item.date}`)).length;
    announce("Saved scan replayed", `${duplicateCount} matching records are already in history · 0 new alerts · no live scan or email.`);
  }

  function exportCsv() {
    const quote = (value) => `"${String(value).replaceAll('"', '""')}"`;
    const lines = [["date", "location", "test_type", "history_status"], ...matched.map((item) => [item.date, item.location, item.type, "recorded"])];
    const blob = new Blob([lines.map((row) => row.map(quote).join(",")).join("\r\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "road-test-notification-history.csv";
    anchor.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    announce("CSV downloaded", `${matched.length} filtered records exported to your device.`);
  }

  const navItems = [
    ["overview", "Overview", "overview"],
    ["history", "Alert history", "history"],
    ["settings", "Preferences", "settings"],
    ["process", "How it works", "process"],
  ];

  return <div className="app-shell">
    <aside className="sidebar">
      <a className="brand" href="#overview" onClick={() => setView("overview")}><span className="brand-mark"><span><Icon name="check" size={22}/></span></span><span><strong>ROAD TEST ALERT</strong><small>ONTARIO · DEMO</small></span></a>
      <div className="sidebar-label">WORKSPACE</div>
      <nav className="side-nav" aria-label="Main navigation">{navItems.map(([id, label, icon]) => <button key={id} className={`nav-item ${view === id ? "active" : ""}`} onClick={() => setView(id)}><Icon name={icon}/><span>{label}</span>{id === "history" && <b>{demoData.notifications.length}</b>}</button>)}</nav>
      <div className="sidebar-bottom"><div className="sidebar-note"><span className="sidebar-note-icon"><Icon name="mail" size={16}/></span><div><strong>Email alerts</strong><small>Configured in GitHub Action</small></div><span className="configured-dot"/></div><div className="profile-chip"><span className="profile-avatar">{profile.name[0].toUpperCase()}</span><span><strong>{profile.name}</strong><small>G road test · Ontario</small></span><span className="profile-more">···</span></div></div>
    </aside>
    <main className="main-panel">
      <header className="app-topbar"><div className="mobile-brand"><span className="brand-mark"><span><Icon name="check" size={20}/></span></span><strong>ROAD TEST ALERT</strong></div><div className="topbar-crumb"><span>DEMO ACCOUNT</span><b>/</b>{navItems.find(([id]) => id === view)?.[1].toUpperCase()}</div><div className="topbar-right"><span className="local-badge"><i/> LOCAL DATA</span><button className="help-button" onClick={() => setView("process")} aria-label="Show how it works">?</button></div></header>
      <div className="main-content">
        {view === "overview" && <Overview rows={matched} onPreview={setPreview} onHistory={() => setView("history")} onReplay={replayScan} filters={filter}/>}
        {view === "history" && <History rows={matched} onPreview={setPreview} filter={filter} setFilter={setFilter} search={search} setSearch={setSearch} onExport={exportCsv}/>}
        {view === "settings" && <Settings/>}
        {view === "process" && <HowItWorks/>}
      </div>
      <footer className="app-footer"><span>ROAD TEST ALERT · LOCAL PRESENTATION DEMO</span><span>Historical sample data · Not affiliated with DriveTest or the Government of Ontario</span></footer>
    </main>
    {toast && <div className="toast" role="status" aria-live="polite"><span className="toast-check"><Icon name="check" size={16}/></span><span><strong>{toast.title}</strong><small>{toast.message}</small></span><button onClick={() => setToast(null)} aria-label="Dismiss notification"><Icon name="close" size={15}/></button></div>}
    <EmailPreview appointment={preview} onClose={() => setPreview(null)}/>
  </div>;
}

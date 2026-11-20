import { useState } from "react";
import { BellRing, CalendarCheck, FileSpreadsheet, MailSearch, ShieldCheck } from "lucide-react";
import { api, useAuth } from "../lib";
import { Spinner } from "../ui";

export function Login() {
  const { setUser, info } = useAuth();
  const [u, setU] = useState("");
  const [p, setP] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async e => {
    e?.preventDefault();
    if (busy) return;
    if (!u.trim() || !p) { setErr("Enter your username and password"); return; }
    setBusy(true); setErr("");
    try { setUser(await api("/auth/login", { method: "POST", body: { username: u.trim(), password: p } })); }
    catch (ex) { setErr(ex.message); }
    finally { setBusy(false); }
  };
  return (
    <div className="login">
      <div className="login-art">
        {[520, 760, 1000].map((s, i) => <div key={s} className="orbit-ring" style={{ width: s, height: s * 0.42, right: -s / 3, top: 120 + i * 40, transform: `rotate(${-18 + i * 6}deg)` }} />)}
        <div className="brand" style={{ padding: 0 }}><div className="brand-mark" /><div><b>ORBIT</b><small>Outlook Reminders, Briefings &amp; Input Tracking</small></div></div>
        <div>
          <h1>Never miss a meeting, deadline or pending input again.</h1>
          <p>ORBIT reads your Outlook mail, understands meetings, deadlines and requests with AI, logs everything to Excel, and follows up automatically.</p>
          <ul>
            <li><MailSearch size={18} /> Automatic e-mail detection from Outlook 2016</li>
            <li><CalendarCheck size={18} /> Meetings, agendas, participants &amp; MoM tracking</li>
            <li><BellRing size={18} /> Reminders before deadlines, chases after</li>
            <li><FileSpreadsheet size={18} /> Live log in Microsoft Excel</li>
            <li><ShieldCheck size={18} /> Runs offline — mail never leaves the office</li>
          </ul>
        </div>
        <small style={{ color: "#7f8fb5" }}>{info?.org_name}</small>
      </div>
      <div className="login-form">
        <form onSubmit={submit} noValidate>
          <div><h1>Sign in</h1><p className="muted" style={{ margin: "6px 0 0" }}>Use your ORBIT account.</p></div>
          <label className="f">Username<input className="in" autoComplete="username" autoFocus value={u} onChange={e => setU(e.target.value)} /></label>
          <label className="f">Password<input className="in" type="password" autoComplete="current-password" value={p} onChange={e => setP(e.target.value)} /></label>
          {err && <div className="err" role="alert">{err}</div>}
          <button className="btn primary" style={{ height: 40 }} disabled={busy}>{busy && <Spinner size={16} />}Sign in</button>
          {info?.demo && (
            <div className="demo-box col">
              <b>Demo accounts</b>
              <span className="muted">Password for all: <code>{info.demo_password}</code></span>
              <div className="row wrap">
                {info.demo_accounts.map(a => (
                  <button type="button" key={a.username} onClick={() => { setU(a.username); setP(info.demo_password); setErr(""); }}>{a.role}</button>
                ))}
              </div>
            </div>
          )}
        </form>
      </div>
    </div>
  );
}

export function ChangePassword() {
  const { setUser, user, logout } = useAuth();
  const [cur, setCur] = useState("");
  const [n1, setN1] = useState("");
  const [n2, setN2] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async e => {
    e.preventDefault();
    if (n1 !== n2) { setErr("The new passwords do not match"); return; }
    setBusy(true); setErr("");
    try { setUser(await api("/auth/change-password", { method: "POST", body: { current_password: cur, new_password: n1 } })); }
    catch (ex) { setErr(ex.message); }
    finally { setBusy(false); }
  };
  return (
    <div className="login" style={{ gridTemplateColumns: "1fr" }}>
      <div className="login-form">
        <form onSubmit={submit}>
          <div><h1>Set a new password</h1><p className="muted" style={{ margin: "6px 0 0" }}>Hi {user.full_name || user.username}, please choose your own password before continuing.</p></div>
          <label className="f">Current password<input className="in" type="password" autoComplete="current-password" value={cur} onChange={e => setCur(e.target.value)} /></label>
          <label className="f">New password<input className="in" type="password" autoComplete="new-password" value={n1} onChange={e => setN1(e.target.value)} /><span className="hint">At least 8 characters, letters and numbers</span></label>
          <label className="f">Repeat new password<input className="in" type="password" autoComplete="new-password" value={n2} onChange={e => setN2(e.target.value)} /></label>
          {err && <div className="err" role="alert">{err}</div>}
          <button className="btn primary" disabled={busy || !cur || !n1}>{busy && <Spinner size={16} />}Save password</button>
          <button type="button" className="btn ghost" onClick={logout}>Sign out</button>
        </form>
      </div>
    </div>
  );
}

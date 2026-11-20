import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  BarChart3, Bell, CalendarDays, CheckSquare, ClipboardList, LayoutDashboard, LogOut, Mail, Menu, Moon, Search,
  Send, Settings as SettingsIcon, Sun, Users,
} from "lucide-react";
import { api, fmtDT, startLive, useAuth, useData } from "./lib";

function useTheme() {
  const [theme, setTheme] = useState(() => { try { return localStorage.getItem("orbit-theme") || "light"; } catch { return "light"; } });
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { localStorage.setItem("orbit-theme", theme); } catch { /* private mode */ }
  }, [theme]);
  return [theme, setTheme];
}

function GlobalSearch() {
  const [q, setQ] = useState("");
  const [res, setRes] = useState(null);
  const [open, setOpen] = useState(false);
  const nav = useNavigate();
  const box = useRef(null);
  useEffect(() => {
    if (q.trim().length < 2) { setRes(null); return undefined; }
    const t = setTimeout(() => api(`/search?q=${encodeURIComponent(q.trim())}`).then(setRes).catch(() => setRes(null)), 220);
    return () => clearTimeout(t);
  }, [q]);
  useEffect(() => {
    const f = e => { if (box.current && !box.current.contains(e.target)) setOpen(false); };
    document.addEventListener("mousedown", f);
    return () => document.removeEventListener("mousedown", f);
  }, []);
  const go = to => { setOpen(false); setQ(""); nav(to); };
  const total = res ? res.meetings.length + res.tasks.length + res.inputs.length + res.emails.length : 0;
  return (
    <div className="search" ref={box}>
      <Search size={16} />
      <input aria-label="Search" placeholder="Search meetings, deadlines, e-mails…" value={q}
        onChange={e => { setQ(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)}
        onKeyDown={e => { if (e.key === "Escape") setOpen(false); }} />
      {open && res && (
        <div className="search-pop">
          {total === 0 && <div className="empty" style={{ padding: 16 }}>No results for “{q}”</div>}
          {res.meetings.length > 0 && <h4>Meetings</h4>}
          {res.meetings.map(m => <a key={`m${m.id}`} href="#" onClick={e => { e.preventDefault(); go(`/meetings?open=${m.id}`); }}>{m.title}<div className="li-sub">{fmtDT(m.start_at)}</div></a>)}
          {res.tasks.length > 0 && <h4>Deadlines & actions</h4>}
          {res.tasks.map(t => <a key={`t${t.id}`} href="#" onClick={e => { e.preventDefault(); go(`/tasks?open=${t.id}`); }}>{t.title}<div className="li-sub">{t.due_at ? `Due ${fmtDT(t.due_at)}` : "No due date"}</div></a>)}
          {res.inputs.length > 0 && <h4>Input requests</h4>}
          {res.inputs.map(r => <a key={`i${r.id}`} href="#" onClick={e => { e.preventDefault(); go(`/inputs?open=${r.id}`); }}>{r.title}<div className="li-sub">{r.received}/{r.total} replied</div></a>)}
          {res.emails.length > 0 && <h4>E-mails</h4>}
          {res.emails.map(m => <a key={`e${m.id}`} href="#" onClick={e => { e.preventDefault(); go(`/inbox?open=${m.id}`); }}>{m.subject}<div className="li-sub">{m.sender_name} · {fmtDT(m.received_at)}</div></a>)}
        </div>
      )}
    </div>
  );
}

/** Desktop notification for new critical/warning alerts (opt-in by the browser). */
function useDesktopNotify(alerts) {
  const seen = useRef(null);
  useEffect(() => {
    if (!alerts) return;
    const ids = new Set(alerts.map(a => a.id));
    if (seen.current === null) { seen.current = ids; return; }
    const fresh = alerts.filter(a => !seen.current.has(a.id) && !a.read && a.severity !== "info");
    seen.current = ids;
    if (fresh.length && "Notification" in window && Notification.permission === "granted") {
      fresh.slice(0, 3).forEach(a => { try { new Notification(`ORBIT · ${a.title}`, { body: a.message || "" }); } catch { /* ignore */ } });
    }
  }, [alerts]);
}

export default function Shell() {
  const { user, logout, can, info } = useAuth();
  const [theme, setTheme] = useTheme();
  const [menu, setMenu] = useState(false);
  const loc = useLocation();
  const nav = useNavigate();
  const { data: dash } = useData("/dashboard");
  const { data: status } = useData("/status");
  const { data: unread } = useData("/alerts?unread=true&limit=50");
  useDesktopNotify(unread);
  useEffect(() => { startLive(); }, []);
  useEffect(() => { setMenu(false); }, [loc.pathname]);
  useEffect(() => {
    if ("Notification" in window && Notification.permission === "default") {
      const ask = () => { Notification.requestPermission().catch(() => {}); window.removeEventListener("click", ask); };
      window.addEventListener("click", ask, { once: true });
    }
  }, []);
  const k = dash?.kpis || {};
  const eng = status?.engine;
  const mailOk = status && (status.mail_source === "demo" || (eng?.last_sync && !eng?.last_sync_error));
  const sourceName = { outlook: "Outlook 2016", imap: "IMAP mailbox", folder: "Drop folder", demo: "Demo mailbox" }[status?.mail_source] || "…";

  const item = (to, Icon, label, count, hot) => (
    <NavLink to={to} end={to === "/"}><Icon size={17} />{label}{count ? <span className={`count ${hot ? "hot" : ""}`}>{count}</span> : null}</NavLink>
  );
  return (
    <div className="shell">
      {menu && <div className="scrim" style={{ zIndex: 54 }} onClick={() => setMenu(false)} />}
      <aside className={`side ${menu ? "open" : ""}`}>
        <div className="brand"><div className="brand-mark" /><div><b>ORBIT</b><small>Smart AI PM Dashboard</small></div></div>
        <nav className="nav col" style={{ gap: 2 }}>
          {item("/", LayoutDashboard, "Dashboard")}
          {item("/inbox", Mail, "AI Inbox", k.review, k.review > 0)}
          <div className="nav-group">Tracking</div>
          {item("/meetings", Users, "Meetings", k.mom_pending, k.mom_pending > 0)}
          {item("/tasks", CheckSquare, "Deadlines & Actions", k.overdue, k.overdue > 0)}
          {item("/inputs", ClipboardList, "Input Tracker", k.depts_pending)}
          {item("/calendar", CalendarDays, "Calendar")}
          <div className="nav-group">Follow-up</div>
          {item("/alerts", Bell, "Alerts", k.unread_alerts)}
          {item("/outbox", Send, "Outbox", k.drafts, k.drafts > 0)}
          {item("/analytics", BarChart3, "Reports")}
          {can("manager") && <><div className="nav-group">System</div>{item("/settings", SettingsIcon, "Settings")}</>}
        </nav>
        <div className="side-foot col" style={{ gap: 6 }}>
          <div className="row"><span className={`dot ${mailOk ? "ok" : eng?.last_sync_error ? "bad" : "warn"}`} /><span>{sourceName}</span></div>
          <div className="faint" style={{ fontSize: 11 }}>
            {status?.mail_source === "demo" ? "Sample data · nothing is really sent" : eng?.last_sync ? `Synced ${fmtDT(eng.last_sync)}` : "Waiting for first sync"}
          </div>
          {info?.org_name && <div className="faint" style={{ fontSize: 11 }}>{info.org_name}</div>}
        </div>
      </aside>
      <div className="main">
        <header className="top">
          <button className="icon-btn menu-btn" aria-label="Menu" onClick={() => setMenu(true)}><Menu size={18} /></button>
          <GlobalSearch />
          <div className="right row">
            {info?.demo && <span className="badge tone-violet hide-sm">DEMO</span>}
            <button className="icon-btn" aria-label="Alerts" onClick={() => nav("/alerts")}><Bell size={17} />{k.unread_alerts > 0 && <span className="badge-n">{k.unread_alerts > 99 ? "99+" : k.unread_alerts}</span>}</button>
            <button className="icon-btn" aria-label="Switch theme" onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>{theme === "dark" ? <Sun size={17} /> : <Moon size={17} />}</button>
            <div className="row hide-sm" style={{ gap: 8, paddingLeft: 6 }}>
              <div style={{ textAlign: "right", lineHeight: 1.2 }}><div style={{ fontWeight: 600 }}>{user.full_name || user.username}</div><div className="faint" style={{ fontSize: 11.5, textTransform: "capitalize" }}>{user.role}</div></div>
            </div>
            <button className="icon-btn" aria-label="Sign out" title="Sign out" onClick={logout}><LogOut size={17} /></button>
          </div>
        </header>
        <main className="content"><Outlet /></main>
      </div>
    </div>
  );
}

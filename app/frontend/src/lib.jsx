import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";

/* ------------------------------------------------------------ API */
export class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

let onUnauthorized = () => {};
export function setUnauthorizedHandler(fn) { onUnauthorized = fn; }

// GitHub Pages demo: the real ORBIT server runs inside the browser (see webdemo.jsx).
const doFetch = import.meta.env.VITE_WEB_DEMO
  ? (url, opts) => import("./webdemo").then(m => m.demoFetch(url, opts))
  : (url, opts) => fetch(url, opts);

export async function api(path, { method = "GET", body, raw } = {}) {
  const opts = { method, credentials: "same-origin", headers: {} };
  if (method !== "GET") opts.headers["X-ORBIT"] = "1";
  if (body !== undefined) { opts.headers["Content-Type"] = "application/json"; opts.body = JSON.stringify(body); }
  let res;
  try { res = await doFetch(`/api${path}`, opts); }
  catch { throw new ApiError(0, "Cannot reach the ORBIT server. Check that it is running."); }
  if (raw) return res;
  let data = null;
  const text = await res.text();
  try { data = text ? JSON.parse(text) : null; } catch { data = { detail: text }; }
  if (!res.ok) {
    let msg = data?.detail;
    if (Array.isArray(msg)) msg = msg.map(d => `${(d.loc || []).slice(-1)[0] || ""}: ${d.msg}`).join("; ");
    if (res.status === 401 && !path.startsWith("/auth/login")) onUnauthorized();
    throw new ApiError(res.status, msg || `Error ${res.status}`);
  }
  return data;
}

/** Download a file from the API (Excel log, calendar invite). */
export async function downloadFile(path, fallbackName) {
  const res = await api(path, { raw: true });
  if (!res.ok) throw new Error("Could not prepare the file");
  const blob = await res.blob();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = (res.headers.get("Content-Disposition") || "").match(/filename="(.+)"/)?.[1] || fallbackName;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

/* ------------------------------------------------------------ live updates
   One poller for the whole app. Pages subscribe and refetch when the server's
   change counter moves (new mail, reminders, other users' edits). */
const listeners = new Set();
let lastN = null;
let timer = null;
async function poll() {
  try {
    const { n } = await api("/changes");
    if (lastN !== null && n !== lastN) listeners.forEach(fn => fn(n));
    lastN = n;
  } catch { /* offline: try again next tick */ }
}
export function startLive() { if (!timer) { poll(); timer = setInterval(poll, 5000); } }
export function stopLive() { clearInterval(timer); timer = null; lastN = null; }
export function bumpLive() { listeners.forEach(fn => fn(-1)); }

/** Load data and reload on server changes. Keeps old data while refreshing. */
export function useData(path, deps = []) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);
  const seq = useRef(0);
  const load = useCallback(async () => {
    if (!path) { setData(null); setLoading(false); return; }
    const my = ++seq.current;
    setLoading(true);
    try {
      const d = await api(path);
      if (my === seq.current) { setData(d); setError(null); }
    } catch (e) {
      if (my === seq.current) setError(e);
    } finally {
      if (my === seq.current) setLoading(false);
    }
  }, [path]); // eslint-disable-line
  useEffect(() => { load(); }, [load, ...deps]); // eslint-disable-line
  useEffect(() => { listeners.add(load); return () => listeners.delete(load); }, [load]);
  return { data, error, loading, reload: load, setData };
}

/* ------------------------------------------------------------ auth */
const AuthCtx = createContext(null);
export const useAuth = () => useContext(AuthCtx);
export function AuthProvider({ children }) {
  const [user, setUser] = useState(undefined);
  const [info, setInfo] = useState(null);
  const logout = useCallback(async () => {
    try { await api("/auth/logout", { method: "POST" }); } catch { /* ignore */ }
    stopLive();
    setUser(null);
  }, []);
  useEffect(() => {
    setUnauthorizedHandler(() => { stopLive(); setUser(null); });
    api("/public").then(setInfo).catch(() => setInfo({ app: "ORBIT" }));
    api("/session").then(r => setUser(r.user)).catch(() => setUser(null));
  }, []);
  const can = useCallback(role => {
    const rank = { viewer: 1, manager: 2, admin: 3 };
    return user && rank[user.role] >= rank[role];
  }, [user]);
  return <AuthCtx.Provider value={{ user, setUser, logout, can, info }}>{children}</AuthCtx.Provider>;
}

/* ------------------------------------------------------------ toasts */
const ToastCtx = createContext(() => {});
export const useToast = () => useContext(ToastCtx);
export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const push = useCallback((msg, tone = "ok") => {
    const id = Math.random();
    setItems(x => [...x.slice(-3), { id, msg, tone }]);
    setTimeout(() => setItems(x => x.filter(i => i.id !== id)), tone === "bad" ? 6500 : 3500);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {items.map(t => <div key={t.id} className={`toast ${t.tone}`}>{t.msg}</div>)}
      </div>
    </ToastCtx.Provider>
  );
}

/** Wrap an async action: disables double clicks, shows errors as toasts. */
export function useAction() {
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  const run = useCallback(async (fn, okMsg) => {
    if (busyRef.current) return undefined;
    busyRef.current = true; setBusy(true);
    try {
      const r = await fn();
      if (okMsg) toast(typeof okMsg === "function" ? okMsg(r) : okMsg);
      bumpLive();
      return r;
    } catch (e) {
      toast(e.message || "Something went wrong", "bad");
      return undefined;
    } finally {
      busyRef.current = false; setBusy(false);
    }
  }, [toast]);
  return [run, busy];
}

/* ------------------------------------------------------------ dates */
const pad = n => String(n).padStart(2, "0");
export const parse = s => (s ? new Date(s) : null);
export function fmtDate(s, { weekday = true, year = false } = {}) {
  const d = parse(s); if (!d) return "—";
  return d.toLocaleDateString("en-GB", { weekday: weekday ? "short" : undefined, day: "numeric", month: "short", year: year ? "numeric" : undefined });
}
export function fmtTime(s) {
  const d = parse(s); if (!d) return "";
  return d.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" });
}
export const fmtDT = (s, o) => (s ? `${fmtDate(s, o)}, ${fmtTime(s)}` : "—");
export function toInput(s) { // ISO -> <input type=datetime-local>
  const d = parse(s); if (!d) return "";
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
export const fromInput = v => (v ? v.slice(0, 16) : null);
export function serverNow(offsetRef) { return new Date(Date.now() + (offsetRef || 0)); }
export function relative(s, now = new Date()) {
  const d = parse(s); if (!d) return "";
  const mins = Math.round((d - now) / 60000);
  const abs = Math.abs(mins);
  let txt;
  if (abs < 1) return "now";
  if (abs < 60) txt = `${abs} min`;
  else if (abs < 60 * 24) txt = `${Math.round(abs / 60)} h`;
  else txt = `${Math.round(abs / 1440)} day${Math.round(abs / 1440) === 1 ? "" : "s"}`;
  return mins > 0 ? `in ${txt}` : `${txt} ago`;
}
export const sameDay = (a, b) => a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();

/* ------------------------------------------------------------ labels */
export const CATEGORY = {
  meeting: ["Meeting", "tone-brand"], deadline: ["Deadline", "tone-warn"], input_request: ["Input request", "tone-violet"],
  document: ["Document", "tone-info"], action: ["Action", "tone-info"], reply: ["Reply", "tone-ok"], update: ["Update", "tone-warn"],
  info: ["Info", "gray"], ignored: ["Ignored", "gray"],
};
export const TASK_STATE = {
  open: ["Open", "tone-info"], overdue: ["Overdue", "tone-bad"], done: ["Done", "tone-ok"], cancelled: ["Cancelled", "gray"],
};
export const MEETING_STATE = {
  scheduled: ["Scheduled", "tone-brand"], held: ["Held", "gray"], cancelled: ["Cancelled", "tone-bad"],
};
export const MOM_STATE = {
  pending: ["MoM pending", "tone-warn"], received: ["MoM received", "tone-ok"], not_required: ["No MoM", "gray"],
};
export const KIND = { deadline: "Deadline", action: "Action", document: "Document" };
export const OUT_STATE = {
  draft: ["Draft", "tone-warn"], queued: ["Queued", "tone-info"], sent: ["Sent", "tone-ok"], failed: ["Failed", "tone-bad"], discarded: ["Discarded", "gray"],
};
export const SEVERITY = { info: "tone-info", warning: "tone-warn", critical: "tone-bad" };

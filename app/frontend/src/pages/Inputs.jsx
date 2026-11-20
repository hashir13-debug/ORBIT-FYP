import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { CheckCircle2, ClipboardList, Clock, Plus, Send, Trash2 } from "lucide-react";
import { OUT_STATE, api, fmtDT, fromInput, relative, toInput, useAction, useAuth, useData } from "../lib";
import { Badge, Confirm, Drawer, Empty, Field, Loading, Modal, StateBadge } from "../ui";

const R_STATE = { pending: ["Pending", "tone-warn"], received: ["Received", "tone-ok"], waived: ["Not needed", "gray"] };
const REQ_STATE = { open: ["Open", "tone-info"], complete: ["Complete", "tone-ok"], cancelled: ["Cancelled", "gray"] };

function InputForm({ req, onClose, onSaved }) {
  const isNew = !req?.id;
  const { data: depts } = useData("/departments");
  const [f, setF] = useState({ title: req?.title || "", details: req?.details || "", due_at: req?.due_at || null,
    departments: req ? req.responses.map(r => r.department) : [] });
  const [err, setErr] = useState("");
  const [run, busy] = useAction();
  const locked = new Set((req?.responses || []).filter(r => r.status === "received").map(r => r.department));
  const save = () => {
    if (!f.title.trim()) return setErr("Title is required");
    if (!f.departments.length) return setErr("Pick at least one department");
    setErr("");
    return run(async () => onSaved(await api(isNew ? "/inputs" : `/inputs/${req.id}`, { method: isNew ? "POST" : "PATCH", body: f })), "Saved");
  };
  return (
    <Modal title={isNew ? "Track an input request" : "Edit request"} onClose={onClose} footer={<>
      {err && <span className="err" style={{ marginRight: "auto" }}>{err}</span>}
      <button className="btn" onClick={onClose}>Cancel</button><button className="btn primary" disabled={busy} onClick={save}>Save</button></>}>
      <div className="col" style={{ gap: 12 }}>
        <Field label="Subject"><input className="in" autoFocus value={f.title} onChange={e => setF({ ...f, title: e.target.value })} /></Field>
        <Field label="Due"><input className="in" type="datetime-local" value={toInput(f.due_at)} onChange={e => setF({ ...f, due_at: fromInput(e.target.value) })} /></Field>
        <Field label="Departments">
          <div className="row wrap" style={{ gap: "8px 16px" }}>{(depts || []).map(d => (
            <label key={d.id} className="check" title={locked.has(d.name) ? "Already replied" : d.email || "No e-mail set"}>
              <input type="checkbox" disabled={locked.has(d.name)} checked={f.departments.includes(d.name)}
                onChange={e => setF({ ...f, departments: e.target.checked ? [...f.departments, d.name] : f.departments.filter(x => x !== d.name) })} />{d.name}</label>))}</div>
        </Field>
        <Field label="Notes"><textarea className="in" rows={3} value={f.details} onChange={e => setF({ ...f, details: e.target.value })} /></Field>
      </div>
    </Modal>
  );
}

function InputDrawer({ id, onClose }) {
  const nav = useNavigate();
  const { can } = useAuth();
  const { data: r, error, reload } = useData(`/inputs/${id}`);
  const [editing, setEditing] = useState(false);
  const [confirm, setConfirm] = useState(null);
  const [run, busy] = useAction();
  if (!r) return <Drawer title="Input request" onClose={onClose}><Loading error={error} retry={reload} /></Drawer>;
  const mgr = can("manager");
  const setResp = (x, status) => run(async () => { await api(`/inputs/${r.id}/responses/${x.id}`, { method: "PATCH", body: { status } }); reload(); },
    status === "received" ? `${x.department}: received` : status === "waived" ? `${x.department}: not needed` : `${x.department}: pending again`);
  const pending = r.responses.filter(x => x.status === "pending");
  const replyFor = x => r.replies?.find(e => e.id === x.email_id);
  return (
    <Drawer onClose={onClose} title={r.title}
      sub={<>{r.due_at ? <>Due {fmtDT(r.due_at, { year: true })} · <b>{relative(r.due_at)}</b></> : "No due date"} · {r.received} of {r.total} replied</>}
      badges={<><Badge tone="gray">{r.ref}</Badge><StateBadge map={REQ_STATE} value={r.status} /></>}
      footer={mgr && <>
        {r.status === "open" && pending.length > 0 && <button className="btn primary" disabled={busy} onClick={() => setConfirm("chase")}><Send size={16} />Remind {pending.length} department{pending.length > 1 ? "s" : ""}</button>}
        <button className="btn" onClick={() => setEditing(true)}>Edit</button>
        {r.status === "open" && <button className="btn ghost" onClick={() => setConfirm("close")}>Close request</button>}
        {r.status !== "open" && <button className="btn ghost" disabled={busy} onClick={() => run(async () => { await api(`/inputs/${r.id}`, { method: "PATCH", body: { status: "open" } }); reload(); }, "Re-opened")}>Re-open</button>}
        {can("admin") && <button className="btn ghost danger" onClick={() => setConfirm("delete")}><Trash2 size={16} /></button>}
      </>}>
      <div className="progress" style={{ height: 9 }}><i style={{ width: `${(r.received / Math.max(r.total, 1)) * 100}%` }} /></div>
      <div className="section"><h3>Departments</h3>
        <div className="list">{r.responses.map(x => {
          const reply = replyFor(x);
          return (
            <div className="li" key={x.id} style={{ cursor: "default", flexWrap: "wrap" }}>
              {x.status === "received" ? <CheckCircle2 size={18} color="var(--ok)" /> : x.status === "waived" ? <CheckCircle2 size={18} className="faint" /> : <Clock size={18} color="var(--warn)" />}
              <div className="grow"><div className="li-title" style={{ cursor: "default" }}>{x.department}</div>
                <div className="li-sub">{x.status === "received" ? <>Received {fmtDT(x.received_at)}{reply && <> · <a href="#" onClick={e => { e.preventDefault(); nav(`/inbox?open=${reply.id}`); }}>open reply</a></>}</> : x.contact_email || <span style={{ color: "var(--bad)" }}>No e-mail — add it in Settings</span>}{x.chases ? ` · ${x.chases} reminder(s)` : ""}</div></div>
              <StateBadge map={R_STATE} value={x.status} />
              {mgr && <select className="in" aria-label={`Status for ${x.department}`} style={{ width: 130, height: 32, padding: "4px 8px" }} value={x.status} onChange={e => setResp(x, e.target.value)} disabled={busy}>
                <option value="pending">Pending</option><option value="received">Received</option><option value="waived">Not needed</option></select>}
            </div>);
        })}</div></div>
      {r.email && <div className="section"><h3>Request e-mail</h3><a href="#" onClick={e => { e.preventDefault(); nav(`/inbox?open=${r.email.id}`); }}>{r.email.subject}</a> <span className="muted">· {fmtDT(r.email.received_at)}</span></div>}
      {r.details && <div className="section"><h3>Details</h3><div className="mail" style={{ maxHeight: 180 }}>{r.details}</div></div>}
      {r.outbox.length > 0 && <div className="section"><h3>Reminders sent</h3><div className="timeline">{r.outbox.map(o =>
        <div key={o.id}><div className="faint" style={{ fontSize: 12 }}>{fmtDT(o.created_at)}</div>{o.to.join(", ")} · <StateBadge map={OUT_STATE} value={o.status} /></div>)}</div></div>}
      {editing && <InputForm req={r} onClose={() => setEditing(false)} onSaved={() => { setEditing(false); reload(); }} />}
      {confirm === "chase" && <Confirm title="Send reminders now?" confirmLabel="Send" busy={busy} onClose={() => setConfirm(null)}
        onConfirm={() => run(async () => { const res = await api(`/inputs/${r.id}/chase`, { method: "POST" }); setConfirm(null); reload(); return res; }, res => `${res.sent} reminder(s) sent`)}>
        A reminder goes to: <b>{pending.map(x => x.department).join(", ")}</b>.</Confirm>}
      {confirm === "close" && <Confirm title="Close this request?" confirmLabel="Close" busy={busy} onClose={() => setConfirm(null)}
        onConfirm={() => run(async () => { await api(`/inputs/${r.id}`, { method: "PATCH", body: { status: "cancelled" } }); setConfirm(null); reload(); }, "Closed")}>
        Reminders to the remaining departments will stop.</Confirm>}
      {confirm === "delete" && <Confirm title="Delete this request?" danger confirmLabel="Delete" busy={busy} onClose={() => setConfirm(null)}
        onConfirm={() => run(async () => { await api(`/inputs/${r.id}`, { method: "DELETE" }); setConfirm(null); onClose(); }, "Deleted")}>This cannot be undone.</Confirm>}
    </Drawer>
  );
}

export default function Inputs() {
  const [params, setParams] = useSearchParams();
  const { can } = useAuth();
  const f = params.get("f") || "open";
  const [adding, setAdding] = useState(false);
  const { data, error, reload } = useData(`/inputs?${f === "all" ? "" : `status=${f}`}`);
  const open = params.get("open");
  const setOpen = id => { const p = new URLSearchParams(params); if (id) p.set("open", id); else p.delete("open"); setParams(p, { replace: !id }); };
  return (
    <>
      <div className="page-head">
        <div className="grow"><h1>Input Tracker</h1><p>Inputs you asked other departments for — who replied, who is late. Replies are matched automatically.</p></div>
        {can("manager") && <button className="btn primary" onClick={() => setAdding(true)}><Plus size={16} />Track a request</button>}
      </div>
      <div className="toolbar">{[["open", "Open"], ["complete", "Complete"], ["cancelled", "Closed"], ["all", "All"]].map(([k, l]) =>
        <button key={k} className={`chip ${f === k ? "on" : ""}`} onClick={() => setParams({ f: k })}>{l}</button>)}</div>
      {!data ? <div className="card"><Loading error={error} retry={reload} /></div> : data.length === 0 ? <div className="card"><Empty icon={ClipboardList}>No input requests</Empty></div> :
        <div className="grid g-2e">{data.map(r => (
          <button key={r.id} className="card kpi" style={{ gap: 10 }} onClick={() => setOpen(r.id)}>
            <div className="row" style={{ width: "100%" }}><b className="grow clip" style={{ fontSize: 15 }}>{r.title}</b><StateBadge map={REQ_STATE} value={r.status} /></div>
            <div className="li-sub">{r.due_at ? `Due ${fmtDT(r.due_at)} · ${relative(r.due_at)}` : "No due date"}</div>
            <div className="progress" style={{ width: "100%" }}><i style={{ width: `${(r.received / Math.max(r.total, 1)) * 100}%` }} /></div>
            <div className="row wrap">{r.responses.map(x => <StateBadge key={x.id} map={{ ...R_STATE, [x.status]: [x.department, R_STATE[x.status][1]] }} value={x.status} />)}</div>
          </button>))}</div>}
      {open && <InputDrawer key={open} id={open} onClose={() => setOpen(null)} />}
      {adding && <InputForm onClose={() => setAdding(false)} onSaved={r => { setAdding(false); reload(); setOpen(r.id); }} />}
    </>
  );
}
